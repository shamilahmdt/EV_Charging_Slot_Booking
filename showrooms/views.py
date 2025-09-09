from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login as auth_login
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponseRedirect
from django.views.decorators.http import require_POST
from django.core.files.storage import FileSystemStorage
from django.urls import reverse
from common.decorators import allow_showroom
from .models import *
from users.models import User
import json
from django.http import JsonResponse


STATUS_CHOICES = [
    ('pending', 'Pending'),
    ('confirmed', 'Confirmed'),
    ('completed', 'Completed'),
    ('cancelled', 'Cancelled'),
]

@login_required
@allow_showroom
def index(request):
    showroom = Showroom.objects.filter(user=request.user).first()
    if not showroom:
        return redirect('showrooms:signup')
    
    vehicles = Vehicle.objects.filter(showroom=showroom, is_active=True)
    testdrive_bookings = TestDriveBooking.objects.filter(vehicle__showroom=showroom).order_by('-created_datetime')
    service_bookings = ServiceBooking.objects.filter(vehicle__showroom=showroom).order_by('-service_date')

    context = {
        'showroom': showroom,
        'vehicles': vehicles,
        'testdrive_bookings': testdrive_bookings,
        'service_bookings': service_bookings,
    }
    return render(request, 'showroom/index.html', context)

def login(request):
    if request.user.is_authenticated:
        return redirect('showrooms:index')
        
    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        
        if not email or not password:
            messages.error(request, "Both email and password are required.")
            return render(request, 'showroom/login.html')
            
        user = authenticate(request, email=email, password=password)
        if user is not None:
            if user.is_showroom:
                auth_login(request, user)
                next_url = request.GET.get('next', reverse('showrooms:index'))
                messages.success(request, "Logged in successfully!")
                return HttpResponseRedirect(next_url)
            else:
                messages.error(request, "This account is not a showroom account.")
        else:
            messages.error(request, "Invalid email or password.")
        
    return render(request, 'showroom/login.html')
    

def signup(request):
    if request.user.is_authenticated:
        return redirect('showrooms:index')
    
    if request.method == 'POST':
        try:
            data = {
                'name': request.POST.get('name', '').strip(),
                'email': request.POST.get('email', '').strip().lower(),
                'password': request.POST.get('password', ''),
                'location': request.POST.get('location', '').strip(),
                'showroom_image': request.FILES.get('showroom_image', None)
            }
            
            # Validate required fields (image is optional)
            if not all([data['name'], data['email'], data['password'], data['location']]):
                messages.error(request, "All fields except image are required.")
                return render(request, 'showroom/signup.html', {'form_data': request.POST})
            
            # Validate email format
            if '@' not in data['email'] or '.' not in data['email']:
                messages.error(request, "Please enter a valid email address.")
                return render(request, 'showroom/signup.html', {'form_data': request.POST})
            
            # Check if email exists
            if User.objects.filter(email=data['email']).exists():
                messages.error(request, "This email is already registered.")
                return render(request, 'showroom/signup.html', {'form_data': request.POST})
            
            # Create user
            user = User.objects.create_user(
                email=data['email'],
                password=data['password'],
                is_showroom=True
            )
            
            # Create showroom with image
            showroom = Showroom(
                user=user,
                name=data['name'],
                location=data['location'],
                showroom_image=data['showroom_image']
            )
            showroom.full_clean()  # Validate model fields
            showroom.save()
            
            auth_login(request, user)
            messages.success(request, 'Welcome aboard! Showroom registered successfully!')
            return redirect('showrooms:index')
            
        except Exception as e:
            messages.error(request, f"An error occurred during registration: {str(e)}. Please try again.")
            return render(request, 'showroom/signup.html', {'form_data': request.POST})
    
    return render(request, 'showroom/signup.html')


@login_required
@allow_showroom
def add_vehicle(request):
    if request.method == 'POST':
        try:
            name = request.POST.get('name', '').strip()
            model = request.POST.get('model', '').strip()
            price = request.POST.get('price', '').strip()
            description = request.POST.get('description', '').strip()
            image = request.FILES.get('image')

            # Basic validation
            if not all([name, model, price, description]):
                messages.error(request, "All fields except image are required.")
                return render(request, 'showroom/add_vehicle.html')
            
            try:
                price = float(price)
                if price < 0:
                    raise ValueError
            except ValueError:
                messages.error(request, "Price must be a valid positive number.")
                return render(request, 'showroom/add_vehicle.html')
            
            showroom = get_object_or_404(Showroom, user=request.user)
            
            vehicle = Vehicle.objects.create(
                showroom=showroom,
                name=name,
                model=model,
                price=price,
                description=description
            )
            
            if image:
                fs = FileSystemStorage()
                filename = fs.save(f'vehicles/{image.name}', image)
                vehicle.image = filename
                vehicle.save()
            
            messages.success(request, "Vehicle added successfully!")
            return redirect('showrooms:index')
        
        except Exception as e:
            messages.error(request, f"An error occurred: {str(e)}. Please try again.")
            return render(request, 'showroom/add_vehicle.html')
    
    return render(request, 'showroom/add_vehicle.html')

@login_required
@allow_showroom
def edit_vehicle(request, vehicle_id):
    vehicle = get_object_or_404(Vehicle, id=vehicle_id, showroom__user=request.user)
    
    if request.method == 'POST':
        try:
            name = request.POST.get('name', '').strip()
            model = request.POST.get('model', '').strip()
            price = request.POST.get('price', '').strip()
            description = request.POST.get('description', '').strip()
            image = request.FILES.get('image')

            # Basic validation
            if not all([name, model, price, description]):
                messages.error(request, "All fields except image are required.")
                return render(request, 'showroom/edit_vehicle.html', {'vehicle': vehicle})
            
            try:
                price = float(price)
                if price < 0:
                    raise ValueError
            except ValueError:
                messages.error(request, "Price must be a valid positive number.")
                return render(request, 'showroom/edit_vehicle.html', {'vehicle': vehicle})
            
            vehicle.name = name
            vehicle.model = model
            vehicle.price = price
            vehicle.description = description
            
            if image:
                fs = FileSystemStorage()
                filename = fs.save(f'vehicles/{image.name}', image)
                vehicle.image = filename
            
            vehicle.save()
            messages.success(request, "Vehicle updated successfully!")
            return redirect('showrooms:index')
        
        except Exception as e:
            messages.error(request, f"An error occurred: {str(e)}. Please try again.")
            return render(request, 'showroom/edit_vehicle.html', {'vehicle': vehicle})
    
    context = {'vehicle': vehicle}
    return render(request, 'showroom/edit_vehicle.html', context)


@login_required
@allow_showroom
@require_POST
def delete_vehicle(request, vehicle_id):
    vehicle = get_object_or_404(Vehicle, id=vehicle_id, showroom__user=request.user)
    vehicle.is_active = False
    vehicle.save()
    return JsonResponse({'status': 'success'})


@require_POST
def update_testdrive_status(request, booking_id):
    try:
        booking = TestDriveBooking.objects.get(id=booking_id, vehicle__showroom__user=request.user)
        new_status = request.POST.get('status')
        if new_status in dict(TestDriveBooking.STATUS_CHOICES):
            booking.status = new_status
            booking.save()
            return JsonResponse({'status': 'success', 'message': 'Status updated'})
        return JsonResponse({'status': 'error', 'message': 'Invalid status'}, status=400)
    except TestDriveBooking.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Booking not found'}, status=404)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)

@require_POST
def update_service_status(request, booking_id):
    try:
        booking = ServiceBooking.objects.get(id=booking_id, vehicle__showroom__user=request.user)
        new_status = request.POST.get('status')
        if new_status in dict(ServiceBooking.BOOKING_STATUS):
            booking.status = new_status
            booking.save()
            return JsonResponse({'status': 'success', 'message': 'Status updated'})
        return JsonResponse({'status': 'error', 'message': 'Invalid status'}, status=400)
    except ServiceBooking.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Booking not found'}, status=404)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)
    
    
@require_POST
def toggle_test_drive_availability(request, vehicle_id):
    try:
        vehicle = Vehicle.objects.get(id=vehicle_id, showroom__user=request.user)
        # Parse JSON body
        data = json.loads(request.body)
        is_available = data.get('is_test_drive_available', False)  # Default to False if not provided
        print(f"Received JSON data: {data}, is_available: {is_available}")
        vehicle.is_test_drive_available = bool(is_available)  # Ensure boolean conversion
        vehicle.save(update_fields=['is_test_drive_available'])
        vehicle.refresh_from_db()  # Ensure we get the latest DB state
        print(f"After save, vehicle.is_test_drive_available: {vehicle.is_test_drive_available}")
        return JsonResponse({
            'status': 'success',
            'message': 'Test drive availability updated',
            'is_test_drive_available': vehicle.is_test_drive_available
        })
    except Vehicle.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Vehicle not found'}, status=404)
    except json.JSONDecodeError:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON data'}, status=400)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)