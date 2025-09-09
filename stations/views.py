import json
import logging
from datetime import datetime, timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login as auth_login
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponseRedirect
from django.views.decorators.http import require_POST
from django.utils import timezone
from django.db.models import Q, Count
from django.core.exceptions import ValidationError
from django.urls import reverse
from common.decorators import allow_station
from .models import Station, Slot, Booking
from users.models import User

logger = logging.getLogger(__name__)

from django.utils import timezone
from django.db.models import Count, Q, Subquery, OuterRef


@login_required(login_url='stations:login')
@allow_station
def dashboard(request):
    station = get_object_or_404(Station, user=request.user)
    today = timezone.now().date()
    
    # Fetch all bookings for today for the station
    today_bookings = Booking.objects.filter(
        slot__station=station,
        booking_date=today
    ).select_related('customer__user', 'slot').order_by('start_time')
    
    # Separate pending and confirmed bookings
    pending_bookings = today_bookings.filter(status='pending')
    confirmed_bookings = today_bookings.filter(status='confirmed')
    
    stats = {
        'total_slots': station.total_slots,
        'available_slots': station.get_available_slots(),
        'today_bookings': today_bookings.count(),
        'pending_bookings': pending_bookings.count(),
        'confirmed_bookings': confirmed_bookings.count(),
        'completed_bookings': today_bookings.filter(status='completed').count()
    }
    
    slots = Slot.objects.filter(station=station).annotate(
        booking_count=Count('bookings', filter=Q(bookings__booking_date=today)),
        current_booking_id=Subquery(
            Booking.objects.filter(
                slot=OuterRef('pk'),
                booking_date=today,
                start_time__lte=timezone.now().time(),
                end_time__gte=timezone.now().time(),
                status__in=['pending', 'confirmed']
            ).values('id')[:1]
        )
    )
    
    context = {
        'station': station,
        'stats': stats,
        'today_bookings': today_bookings,
        'pending_bookings': pending_bookings,
        'confirmed_bookings': confirmed_bookings,
        'slots': slots,
    }
    return render(request, 'station/dashboard.html', context)


# Station Login View
def station_login(request):
    if request.user.is_authenticated:
        return redirect('stations:dashboard')
    
    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        
        if not email or not password:
            messages.error(request, "Please provide both email and password.")
            return render(request, 'station/login.html')
        
        user = authenticate(request, email=email, password=password)
        if user is not None:
            if user.is_station:
                auth_login(request, user)
                next_url = request.GET.get('next', reverse('stations:dashboard'))
                messages.success(request, "Logged in successfully!")
                return HttpResponseRedirect(next_url)
            else:
                messages.error(request, "This account is not authorized for station management.")
        else:
            messages.error(request, "Invalid email or password.")
    
    return render(request, 'station/login.html')


import logging
from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.shortcuts import render, redirect
from django.core.exceptions import ValidationError
from users.models import User  # Import custom User model
from .models import Station, Slot
from django.utils import timezone

logger = logging.getLogger(__name__)

def station_signup(request):
    if request.user.is_authenticated:
        return redirect('stations:dashboard')
    
    if request.method == 'POST':
        try:
            # Capture all required fields from POST
            data = {
                'name': request.POST.get('name', '').strip(),
                'email': request.POST.get('email', '').strip().lower(),
                'password': request.POST.get('password', ''),
                'location': request.POST.get('location', '').strip(),
                'latitude': request.POST.get('latitude', '').strip(),
                'longitude': request.POST.get('longitude', '').strip(),
                'contact_number': request.POST.get('contact_number', '').strip(),
                'total_slots': request.POST.get('total_slots', '').strip(),
                'image': request.FILES.get('image')  # Handle file upload
            }

            # Basic required field check
            required_fields = ['name', 'email', 'password', 'location', 'latitude', 'longitude', 'total_slots']
            if not all(data[field] for field in required_fields):
                messages.error(request, "All fields except image are required.")
                return render(request, 'station/signup.html', {'form_data': request.POST})

            # Validate email format
            if '@' not in data['email'] or '.' not in data['email']:
                messages.error(request, "Please enter a valid email address.")
                return render(request, 'station/signup.html', {'form_data': request.POST})

            # Check for existing email
            if User.objects.filter(email=data['email']).exists():
                messages.error(request, "This email is already registered.")
                return render(request, 'station/signup.html', {'form_data': request.POST})

            # Convert latitude, longitude, and total_slots to appropriate types
            try:
                data['latitude'] = float(data['latitude'])
                data['longitude'] = float(data['longitude'])
                data['total_slots'] = int(data['total_slots'])
            except ValueError:
                messages.error(request, "Latitude, longitude, and total slots must be valid numbers.")
                return render(request, 'station/signup.html', {'form_data': request.POST})

            # Validate total_slots
            if data['total_slots'] < 1:
                messages.error(request, "Total slots must be at least 1.")
                return render(request, 'station/signup.html', {'form_data': request.POST})

            # Create User with custom fields
            user = User.objects.create_user(
                email=data['email'],
                password=data['password'],
                is_station=True,  # Custom field from your User model
                phone_number=data['contact_number']  # Custom field from your User model
            )

            # Create Station
            station = Station(
                user=user,
                name=data['name'],
                location=data['location'],
                latitude=data['latitude'],
                longitude=data['longitude'],
                total_slots=data['total_slots'],
                contact_number=data['contact_number'],
                email=data['email'],
                image=data['image'] if data['image'] else None
            )
            
            # Run model validation
            station.full_clean()
            station.save()

            # Create slots
            for i in range(1, data['total_slots'] + 1):
                Slot.objects.create(
                    station=station,
                    slot_number=i,
                    slot_type='standard'
                )

            # Log in the user and redirect
            auth_login(request, user)
            messages.success(request, "Station registered successfully! Welcome aboard!")
            return redirect('stations:dashboard')

        except ValidationError as e:
            messages.error(request, f"Validation error: {str(e)}")
            return render(request, 'station/signup.html', {'form_data': request.POST})
        except ValueError as e:
            messages.error(request, f"Invalid input: {str(e)}")
            return render(request, 'station/signup.html', {'form_data': request.POST})
        except Exception as e:
            logger.error(f"Signup error: {str(e)}", exc_info=True)
            messages.error(request, "An error occurred during registration. Please try again.")
            return render(request, 'station/signup.html', {'form_data': request.POST})
    
    return render(request, 'station/signup.html')



logger = logging.getLogger(__name__)

@login_required(login_url='stations:login')
@allow_station
def manage_slots(request):
    station = get_object_or_404(Station, user=request.user)
    
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            action = data.get('action')
            logger.debug(f"Received slot update request: {data}")
            
            if action == 'create':
                slot_number = int(data.get('slot_number', 0))
                if slot_number <= 0:
                    raise ValueError("Slot number must be positive.")
                if slot_number > station.total_slots:
                    station.total_slots = slot_number
                    station.full_clean()
                    station.save()
                    logger.info(f"Increased station {station.id} total_slots to {station.total_slots}")
                
                slot = Slot(
                    station=station,
                    slot_number=slot_number,
                    slot_type=data.get('slot_type', 'standard'),
                    power_output=float(data.get('power_output', 0)),
                    is_available=data.get('is_available', True),
                    charge_per_30min=data.get('charge_per_30min', 25.00)  # New field
                )
                slot.full_clean()
                slot.save()
                logger.info(f"Created slot {slot.id} for station {station.id}")
                return JsonResponse({
                    'status': 'success',
                    'message': f'Slot {slot.slot_number} created successfully',
                    'new_total_slots': station.total_slots
                })
                
            elif action == 'update':
                slot = get_object_or_404(Slot, id=data.get('slot_id'), station=station)
                maintenance_mode = data.get('maintenance_mode', slot.maintenance_mode)
                
                if maintenance_mode and slot.bookings.filter(
                    booking_date__gte=timezone.now().date(),
                    status__in=['pending', 'confirmed']
                ).exists():
                    logger.warning(f"Cannot update slot {slot.id}: has active bookings")
                    return JsonResponse({
                        'status': 'error',
                        'message': 'Cannot start maintenance on a slot with active bookings'
                    }, status=400)
                
                slot.maintenance_mode = maintenance_mode
                slot.is_available = data.get('is_available', not maintenance_mode)
                slot.power_output = float(data.get('power_output', slot.power_output))
                slot.slot_type = data.get('slot_type', slot.slot_type)
                slot.charge_per_30min = data.get('charge_per_30min', slot.charge_per_30min)  # New field
                slot.full_clean()
                slot.save()
                logger.info(f"Updated slot {slot.id}")
                return JsonResponse({
                    'status': 'success',
                    'message': f'Slot {slot.slot_number} updated successfully'
                })
                
            elif action == 'delete':
                slot = get_object_or_404(Slot, id=data.get('slot_id'), station=station)
                if slot.bookings.filter(
                    booking_date__gte=timezone.now().date(),
                    status__in=['pending', 'confirmed']
                ).exists():
                    logger.warning(f"Cannot delete slot {slot.id}: has active bookings")
                    return JsonResponse({
                        'status': 'error',
                        'message': 'Cannot delete slot with active bookings'
                    }, status=400)
                slot_number = slot.slot_number
                slot.delete()
                logger.info(f"Deleted slot {slot_number} from station {station.id}")
                return JsonResponse({
                    'status': 'success',
                    'message': f'Slot {slot_number} deleted successfully'
                })
                
            return JsonResponse({'status': 'error', 'message': 'Invalid action'}, status=400)
                
        except json.JSONDecodeError:
            return JsonResponse({'status': 'error', 'message': 'Invalid JSON format'}, status=400)
        except ValidationError as e:
            error_msg = e.message_dict if hasattr(e, 'message_dict') else {'__all__': [str(e)]}
            return JsonResponse({'status': 'error', 'message': error_msg}, status=400)
        except Slot.DoesNotExist:
            return JsonResponse({'status': 'error', 'message': 'Slot not found'}, status=404)
        except ValueError as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)
        except Exception as e:
            logger.error(f"Error in manage_slots: {str(e)}", exc_info=True)
            return JsonResponse({'status': 'error', 'message': f'Server error: {str(e)}'}, status=500)
    
    context = {
        'station': station,
        'slots': Slot.objects.filter(station=station).order_by('slot_number')
    }
    return render(request, 'station/manage_slots.html', context)

# Slot Details View
@login_required(login_url='stations:login')
@allow_station
def slot_details(request, slot_id):
    slot = get_object_or_404(Slot, id=slot_id, station__user=request.user)
    today = timezone.now().date()
    
    context = {
        'slot': slot,
        'today_bookings': slot.get_today_bookings(),
        'upcoming_bookings': slot.bookings.filter(
            booking_date__gt=today,
            status__in=['pending', 'confirmed']
        ).order_by('booking_date', 'start_time'),
        'maintenance_history': slot.bookings.filter(
            status='completed'
        ).order_by('-booking_date')[:10]
    }
    return render(request, 'station/slot_details.html', context)

# Update Booking Status View
@login_required(login_url='stations:login')
@allow_station
@require_POST
def update_booking_status(request, booking_id):
    try:
        booking = get_object_or_404(
            Booking,
            id=booking_id,
            slot__station__user=request.user
        )
        data = json.loads(request.body)
        status = data.get('status')
        
        if status not in dict(Booking.BOOKING_STATUS):
            raise ValidationError("Invalid status provided")
        
        if status == 'completed':
            charge_end = data.get('charge_percentage_end')
            if charge_end is None:
                raise ValidationError("Charge end percentage is required for completion")
            booking.complete_booking(charge_end)
            logger.info(f"Completed booking {booking.id}")
        else:
            booking.status = status
            booking.save()
            if status in ['completed', 'cancelled']:
                booking.slot.is_available = True
                booking.slot.save()
            logger.info(f"Updated booking {booking.id} status to {status}")
        
        return JsonResponse({
            'status': 'success',
            'message': f'Booking status updated to {status}'
        })
    
    except ValidationError as e:
        return JsonResponse({
            'status': 'error',
            'message': str(e)
        }, status=400)
    except Exception as e:
        logger.error(f"Error updating booking {booking_id}: {str(e)}", exc_info=True)
        return JsonResponse({
            'status': 'error',
            'message': 'Failed to update booking status'
        }, status=500)

# Station Profile View
@login_required(login_url='stations:login')
@allow_station
def station_profile(request):
    station = get_object_or_404(Station, user=request.user)
    
    if request.method == 'POST':
        try:
            station.name = request.POST.get('name', '').strip()
            station.location = request.POST.get('location', '').strip()
            station.description = request.POST.get('description', '').strip()
            station.contact_number = request.POST.get('contact_number', '').strip()
            station.email = request.POST.get('email', '').strip()
            
            if 'image' in request.FILES:
                station.image = request.FILES['image']
            
            opening_time = request.POST.get('opening_time')
            closing_time = request.POST.get('closing_time')
            if opening_time and closing_time:
                station.opening_time = opening_time
                station.closing_time = closing_time
            
            station.full_clean()
            station.save()
            messages.success(request, 'Profile updated successfully!')
            logger.info(f"Updated profile for station {station.id}")
            return redirect('stations:profile')
        
        except ValidationError as e:
            messages.error(request, f"Validation error: {str(e)}")
        except Exception as e:
            logger.error(f"Error updating profile: {str(e)}", exc_info=True)
            messages.error(request, f"Error updating profile: {str(e)}")
    
    context = {
        'station': station
    }
    return render(request, 'station/profile.html', context)

# Booking Calendar View
@login_required(login_url='stations:login')
@allow_station
def booking_calendar(request):
    station = get_object_or_404(Station, user=request.user)
    today = timezone.now().date()
    
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    
    try:
        start_date = datetime.strptime(start_date, '%Y-%m-%d').date() if start_date else today
        end_date = datetime.strptime(end_date, '%Y-%m-%d').date() if end_date else (today + timedelta(days=6))
    except ValueError:
        start_date = today
        end_date = today + timedelta(days=6)
    
    bookings = Booking.objects.filter(
        slot__station=station,
        booking_date__range=[start_date, end_date]
    ).select_related('slot', 'customer')
    
    booking_data = {}
    for booking in bookings:
        date_key = booking.booking_date.strftime('%Y-%m-%d')
        if date_key not in booking_data:
            booking_data[date_key] = {}
        
        slot_key = f'Slot {booking.slot.slot_number}'
        if slot_key not in booking_data[date_key]:
            booking_data[date_key][slot_key] = []
        
        booking_data[date_key][slot_key].append(booking)
    
    context = {
        'station': station,
        'slots': station.slots.all(),
        'booking_data': booking_data,
        'start_date': start_date,
        'end_date': end_date,
        'date_range': [(start_date + timedelta(days=x)) for x in range((end_date - start_date).days + 1)]
    }
    return render(request, 'station/booking_calendar.html', context)