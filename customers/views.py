from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login as auth_login
from django.contrib import messages
from django.urls import reverse
from django.http import HttpResponseRedirect, JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.db.models import Q, Count
from datetime import datetime, timedelta

from users.models import User
from customers.models import Customer, Notification
from stations.models import Station, Slot, Booking
from showrooms.models import Showroom, Vehicle, ServiceBooking, TestDriveBooking

import googlemaps
from django.conf import settings
import logging
from django.core.mail import send_mail

# import json
from django.http import JsonResponse


logger = logging.getLogger(__name__)


def handle_booking_error(request, error_message):
    """Utility function to handle booking errors"""
    messages.error(request, str(error_message))
    return redirect(request.META.get('HTTP_REFERER', 'customers:dashboard'))

@login_required(login_url='/login/')
def index(request):
    customer = get_object_or_404(Customer, user=request.user)
    context = {
        'customer': customer,
        'recent_bookings': Booking.objects.filter(customer=customer)
                          .order_by('-booking_date', '-start_time')[:3],
        'active_service_bookings': ServiceBooking.objects.filter(
            customer=customer,
            status__in=['pending', 'confirmed']
        ).order_by('service_date')[:3]
    }
    return render(request, 'customer/index.html', context=context)

def login(request):
    if request.user.is_authenticated:
        return redirect('customers:dashboard')
        
    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        
        if not email or not password:
            messages.error(request, "Both email and password are required.")
            return render(request, 'customer/login.html')
            
        user = authenticate(email=email, password=password)
        if user is not None:
            if user.is_customer:
                auth_login(request, user)
                next_url = request.GET.get('next', reverse('customers:dashboard'))
                return HttpResponseRedirect(next_url)
            else:
                messages.error(request, "This account is not a customer account.")
        else:
            messages.error(request, "Invalid email or password.")
        
    return render(request, 'customer/login.html')

def signup(request):
    if request.user.is_authenticated:
        return redirect('customers:dashboard')
        
    context = {}
    if request.method == 'POST':
        data = {
            'first_name': request.POST.get('first_name', '').strip(),
            'email': request.POST.get('email', '').strip().lower(),
            'password': request.POST.get('password', ''),
            'phone_number': request.POST.get('phone_number', '').strip(),
            'vehicle': request.POST.get('vehicle', '').strip()
        }
        
        if not all(data.values()):
            messages.error(request, "All fields are required.")
            context['form_data'] = request.POST
            return render(request, 'customer/signup.html', context)

        if '@' not in data['email'] or '.' not in data['email']:
            messages.error(request, "Please enter a valid email address.")
            context['form_data'] = request.POST
            return render(request, 'customer/signup.html', context)

        if User.objects.filter(email=data['email']).exists():
            messages.error(request, "Email already exists.")
            context['form_data'] = request.POST
            return render(request, 'customer/signup.html', context)
        
        try:
            user = User.objects.create_user(
                first_name=data['first_name'],
                email=data['email'],
                password=data['password'],
                phone_number=data['phone_number'],
                is_customer=True
            )
            
            Customer.objects.create(
                user=user,
                vehicle=data['vehicle']
            )
            
            auth_login(request, user)
            messages.success(request, 'Welcome to EV Charging Station! Your account has been created successfully.')
            return redirect('customers:dashboard')
            
        except Exception as e:
            messages.error(request, f"An error occurred during registration: {str(e)}. Please try again.")
            context['form_data'] = request.POST
            
    return render(request, 'customer/signup.html', context)

@login_required(login_url='/login/')
def dashboard(request):
    # Check if user is a customer
    if not hasattr(request.user, 'is_customer') or not request.user.is_customer:
        return redirect('showrooms:index')  # Redirect non-customers to showroom dashboard
    
    # Try to get customer profile, redirect to signup if not found
    try:
        customer = Customer.objects.get(user=request.user)
    except Customer.DoesNotExist:
        messages.info(request, "Please complete your customer profile to access the dashboard.")
        return redirect('customers:signup')
    
    today = timezone.now().date()
    booking_stats = Booking.objects.filter(customer=customer).aggregate(
        total_bookings=Count('id'),
        upcoming_count=Count('id', filter=Q(
            booking_date__gte=today,
            status__in=['pending', 'confirmed']
        )),
        completed_count=Count('id', filter=Q(status='completed'))
    )
    
    context = {
        'customer': customer,
        'stats': booking_stats,
        'charging_bookings': Booking.objects.filter(
            customer=customer,
            booking_date__gte=today - timedelta(days=30)
        ).select_related('slot__station').order_by('-booking_date', '-start_time'),
        'service_bookings': ServiceBooking.objects.filter(
            customer=customer,
            service_date__gte=today - timedelta(days=30)
        ).select_related('vehicle__showroom').order_by('-service_date')
    }
    return render(request, 'customer/dashboard.html', context)

import re

@login_required
def profile(request):
    customer = get_object_or_404(Customer, user=request.user)
    
    # Fetch booking history
    charging_bookings = Booking.objects.filter(
        customer=customer
    ).select_related('slot__station').order_by('-booking_date', '-start_time')[:10]  # Limit to 10 for display
    
    service_bookings = ServiceBooking.objects.filter(
        customer=customer
    ).select_related('vehicle__showroom').order_by('-service_date')[:10]  # Limit to 10
    
    context = {
        'customer': customer,
        'charging_bookings': charging_bookings,
        'service_bookings': service_bookings,
    }
    
    if request.method == 'POST':
        try:
            user = request.user
            first_name = request.POST.get('first_name', '').strip()
            last_name = request.POST.get('last_name', '').strip()
            phone_number = request.POST.get('phone_number', '').strip()
            vehicle = request.POST.get('vehicle', '').strip()
            
            # Validation
            if not all([first_name, phone_number, vehicle]):
                raise ValidationError("First name, phone number, and vehicle are required.")
            if not re.match(r'^\+?\d{10,15}$', phone_number):
                raise ValidationError("Phone number must be 10-15 digits (e.g., +1234567890 or 1234567890).")
            if len(first_name) > 50 or len(last_name) > 50:
                raise ValidationError("Names must be 50 characters or less.")
            if len(vehicle) > 100:
                raise ValidationError("Vehicle model must be 100 characters or less.")
            
            # Update User model
            user.first_name = first_name
            user.last_name = last_name
            user.phone_number = phone_number
            user.save()
            
            # Update Customer model
            customer.vehicle = vehicle
            customer.save()
            
            messages.success(request, 'Profile updated successfully!')
            return redirect('customers:profile')
            
        except ValidationError as e:
            messages.error(request, str(e))
        except Exception as e:
            messages.error(request, f"Error updating profile: {str(e)}. Please try again.")
    
    return render(request, 'customer/profile.html', context)


from math import radians, sin, cos, sqrt, atan2
from django.db.models import Min, Max
from django.db import transaction

@login_required(login_url='/login/')
def bookslot(request):
    customer = get_object_or_404(Customer, user=request.user)
    today = timezone.now().date()

    # Get user's latitude and longitude from GET params (set by frontend)
    user_lat = request.GET.get('lat')
    user_lon = request.GET.get('lon')

    stations = Station.objects.filter(is_active=True).annotate(
        min_charge=Min('slots__charge_per_30min'),
        max_charge=Max('slots__charge_per_30min')
    ).order_by('name')
    
    gmaps = googlemaps.Client(key=settings.GOOGLE_MAPS_API_KEY)

    if user_lat and user_lon:
        try:
            user_lat = float(user_lat)
            user_lon = float(user_lon)
            user_location = (user_lat, user_lon)
            stations_with_distance = []
            destinations = [(station.latitude, station.longitude) for station in stations if station.latitude and station.longitude]
            if destinations:
                distance_matrix = gmaps.distance_matrix(
                    origins=user_location,
                    destinations=destinations,
                    mode="driving",
                    units="metric"
                )
                for station, result in zip([s for s in stations if s.latitude and s.longitude], distance_matrix['rows'][0]['elements']):
                    if result['status'] == 'OK':
                        distance_km = result['distance']['value'] / 1000
                        stations_with_distance.append((station, distance_km))
                    else:
                        stations_with_distance.append((station, float('inf')))
                for station in stations:
                    if not (station.latitude and station.longitude):
                        stations_with_distance.append((station, float('inf')))
                stations_with_distance.sort(key=lambda x: x[1])
                stations = [s[0] for s in stations_with_distance]
        except ValueError:
            messages.error(request, "Invalid latitude or longitude format.")
        except googlemaps.exceptions.ApiError as e:
            messages.error(request, f"Error fetching distances: {str(e)}")

    context = {
        'stations': stations,
        'upcoming_bookings': Booking.objects.filter(
            customer=customer,
            booking_date__gte=today,
            status__in=['pending', 'confirmed']
        ).select_related('slot__station').order_by('booking_date', 'start_time'),
        'today': today,
        'user_lat': user_lat,
        'user_lon': user_lon,
        'notifications': Notification.objects.filter(customer=customer)[:10],  # Last 10 notifications
        'unread_notifications_count': Notification.objects.filter(customer=customer, is_read=False).count()
    }
        

    if request.method == 'POST':
        try:
            station_id = request.POST.get('station')
            slot_ids = request.POST.getlist('slot')
            booking_date_str = request.POST.get('booking_date')
            start_times = request.POST.getlist('start_time')

            logger.debug(f"POST data: station_id={station_id}, slot_ids={slot_ids}, booking_date={booking_date_str}, start_times={start_times}")

            if not (station_id and slot_ids and booking_date_str and start_times):
                raise ValidationError("Please fill in all required fields.")

            booking_date = datetime.strptime(booking_date_str, '%Y-%m-%d').date()
            if booking_date < today:
                raise ValidationError("Cannot book slots for past dates.")

            station = get_object_or_404(Station, id=station_id, is_active=True)
            bookings_to_create = []
            slots_to_check = []

            if len(slot_ids) != len(start_times):
                raise ValidationError("Number of slots and start times must match.")

            with transaction.atomic():
                for slot_id, start_time_str in zip(slot_ids, start_times):
                    logger.debug(f"Checking slot_id={slot_id}, start_time={start_time_str}")
                    slot = Slot.objects.select_for_update().get(
                        id=slot_id,
                        station=station,
                        maintenance_mode=False
                    )
                    start_time = datetime.strptime(start_time_str, '%H:%M').time()
                    end_time = (datetime.combine(datetime.min, start_time) + timedelta(hours=1)).time()

                    if not (station.opening_time <= start_time < station.closing_time and
                            station.opening_time < end_time <= station.closing_time):
                        raise ValidationError(f"Booking must be within station hours ({station.opening_time} - {station.closing_time}).")

                    if Booking.objects.filter(
                        slot=slot,
                        booking_date=booking_date,
                        status__in=['pending', 'confirmed'],
                        start_time__lt=end_time,
                        end_time__gt=start_time
                    ).exists():
                        raise ValidationError(f"Slot {slot.slot_number} is already booked for {start_time_str}.")

                    booking = Booking(
                        customer=customer,
                        slot=slot,
                        booking_date=booking_date,
                        start_time=start_time,
                        end_time=end_time,
                        status='pending',
                        amount=50.00
                    )
                    bookings_to_create.append(booking)
                    slots_to_check.append((slot, start_time, end_time))

                # Create bookings
                created_bookings = Booking.objects.bulk_create(bookings_to_create)

                # Check slot availability after all bookings are created
                for slot, start_time, end_time in slots_to_check:
                    all_bookings = Booking.objects.filter(
                        slot=slot,
                        booking_date=booking_date,
                        status__in=['pending', 'confirmed']
                    )
                    booked_times = [(b.start_time, b.end_time) for b in all_bookings]
                    current_time = station.opening_time
                    all_slots_booked = True
                    while current_time < station.closing_time:
                        slot_end = (datetime.combine(datetime.min, current_time) + timedelta(hours=1)).time()
                        if slot_end > station.closing_time:
                            break
                        if not any(current_time < end and slot_end > start for start, end in booked_times):
                            all_slots_booked = False
                            break
                        current_time = slot_end
                    if all_slots_booked:
                        slot.is_available = False
                        slot.save()

                # Create notifications for each booking
                for booking in created_bookings:
                    Notification.objects.create(
                        customer=customer,
                        title="Booking Pending",
                        message=f"Your booking for {booking.slot.station.name} (Slot {booking.slot.slot_number}) at {booking.start_time.strftime('%H:%M')} on {booking.booking_date} is pending payment.",
                        booking=booking
                    )
                    if user_lat and user_lon:
                        create_journey_notification(booking, float(user_lat), float(user_lon))

                
                booking_ids = [booking.id for booking in created_bookings]
                

                messages.info(request, "Proceed to payment to confirm your booking.")
                return redirect('customers:process_payment', booking_ids=','.join(map(str, booking_ids)))

        except ValidationError as e:
            messages.error(request, str(e))
        except Slot.DoesNotExist:
            messages.error(request, "Selected slot does not exist or is under maintenance.")
        except Exception as e:
            logger.error(f"Booking error: {str(e)}", exc_info=True)
            messages.error(request, f"An error occurred: {str(e)}. Please try again.")

    return render(request, 'customer/bookslot.html', context)


def haversine(lat1, lon1, lat2, lon2):
    """Calculate distance between two points on Earth in kilometers."""
    R = 6371.0  # Earth radius in km
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    return R * c


@login_required(login_url='/login/')
def process_payment(request, booking_ids):
    from django.db import transaction
    
    booking_ids = [int(bid) for bid in booking_ids.split(',')]
    bookings = Booking.objects.filter(id__in=booking_ids, customer__user=request.user, status='pending')
    
    if not bookings.exists():
        messages.error(request, "No valid bookings found for payment.")
        return redirect('customers:bookslot')

    total_amount = sum(booking.amount for booking in bookings)

    if request.method == 'POST':
        try:
            # Simulate payment processing
            payment_success = True
            
            if payment_success:
                with transaction.atomic():
                    customer = bookings.first().customer
                    for booking in bookings:
                        booking.payment_status = 'completed'
                        booking.confirm_booking()
                        
                        dummy_id = str(uuid.uuid4())[:8]
                        Notification.objects.create(
                            customer=customer,
                            title="Payment Confirmed",
                            message=f"Successfully confirmed your payment is completed for booking at {booking.slot.station.name}. Transaction ID: {dummy_id}",
                            booking=booking
                        )
                
                messages.success(request, f"Payment of ₹{total_amount} completed! Booking confirmed.")
                return redirect('customers:bookslot')
            
            else:
                for booking in bookings:
                    booking.slot.is_available = True
                    booking.slot.save()
                    booking.delete()
                messages.error(request, "Payment failed. Booking cancelled.")
                return redirect('customers:bookslot')

        except ValidationError as e:
            messages.error(request, str(e))
        except Exception as e:
            messages.error(request, f"Payment error: {str(e)}. Please try again.")

    context = {
        'bookings': bookings,
        'total_amount': total_amount,
    }
    return render(request, 'customer/process_payment.html', context)


@login_required
def get_available_slots(request, station_id, date):
    try:
        booking_date = datetime.strptime(date, '%Y-%m-%d').date()
    except ValueError:
        return JsonResponse({'error': 'Invalid date format. Use YYYY-MM-DD.'}, status=400)

    station = get_object_or_404(Station, id=station_id, is_active=True)
    
    if booking_date < timezone.now().date():
        return JsonResponse({'error': "Cannot check availability for past dates."}, status=400)
    
    # Fetch all slots, regardless of is_available, but exclude maintenance mode
    slots = Slot.objects.filter(
        station=station,
        maintenance_mode=False
    )
    bookings = Booking.objects.filter(
        slot__station=station,
        booking_date=booking_date,
        status__in=['pending', 'confirmed']
    )
    
    slot_data = []
    for slot in slots:
        booked_times = bookings.filter(slot=slot).values_list('start_time', 'end_time')
        available_times = []
        all_times = []  # To include both available and booked times
        
        current_time = station.opening_time
        end_time = station.closing_time
        
        while current_time < end_time:
            slot_end = (datetime.combine(datetime.min, current_time) + timedelta(hours=1)).time()
            if slot_end > end_time:
                break
            
            is_booked = any(
                current_time < booked_end and slot_end > booked_start
                for booked_start, booked_end in booked_times
            )
            
            time_slot = {
                'start': current_time.strftime('%H:%M'),
                'end': slot_end.strftime('%H:%M'),
                'is_booked': is_booked
            }
            all_times.append(time_slot)
            if not is_booked:
                available_times.append(time_slot)
            
            current_time = slot_end
        
        slot_data.append({
            'id': slot.id,
            'number': slot.slot_number,
            'type': slot.slot_type,  # Include slot_type from Slot model
            'charge_per_30min': float(slot.charge_per_30min or 25.00),  # Convert Decimal to float for JSON
            'charge_per_hour': float((slot.charge_per_30min or 25.00) * 2),
            'available_times': available_times,  # For internal use if needed
            'all_times': all_times  # For display in frontend
        })
    
    return JsonResponse({'slots': slot_data})


@login_required
def slotdetails(request):
    customer = get_object_or_404(Customer, user=request.user)
    today = timezone.now().date()
    
    context = {
        'recent_bookings': Booking.objects.filter(
            customer=customer
        ).select_related('slot__station').order_by('-booking_date', '-start_time'),
        'upcoming_bookings': Booking.objects.filter(
            customer=customer,
            booking_date__gte=today,
            status__in=['pending', 'confirmed']
        ).select_related('slot__station').order_by('booking_date', 'start_time'),
        'completed_bookings': Booking.objects.filter(
            customer=customer,
            status='completed'
        ).select_related('slot__station').order_by('-booking_date', '-start_time')
    }
    
    return render(request, 'customer/slotdetails.html', context)

@login_required
def slot_booking_detail(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related('slot__station', 'customer'),
        id=booking_id,
        customer__user=request.user
    )
    
    context = {
        'booking': booking,
        'station': booking.slot.station,
        'can_cancel': (
            booking.booking_date > timezone.now().date() and 
            booking.status in ['pending', 'confirmed']
        )
    }
    
    return render(request, 'customer/slot_booking_detail.html', context)

def showroom(request):
    customer = get_object_or_404(Customer, user=request.user)
    context = {
        'showrooms': Showroom.objects.filter(is_active=True).order_by('name'),
        'vehicles': Vehicle.objects.filter(is_active=True, is_test_drive_available=True).select_related('showroom').order_by('showroom', 'name'),
        'testdrive_bookings': TestDriveBooking.objects.filter(customer=customer).select_related('vehicle__showroom').order_by('-created_datetime'),
        'service_bookings': ServiceBooking.objects.filter(customer=customer).select_related('vehicle__showroom').order_by('-service_date'),
        'today': timezone.now().date()
    }
    return render(request, 'customer/showroom.html', context)

@login_required
def book_test_drive(request):
    customer = get_object_or_404(Customer, user=request.user)
    
    if request.method != 'POST':
        messages.error(request, "Invalid request method.")
        return redirect('customers:showroom')
        
    try:
        data = {
            'vehicle_id': request.POST.get('vehicle_id'),
            'testdrive_date': request.POST.get('testdrive_date'),
            'description': request.POST.get('description', '').strip()
        }
        
        if not all(data.values()):
            raise ValidationError("All fields are required.")
        
        testdrive_date = datetime.strptime(data['testdrive_date'], '%Y-%m-%d').date()
        if testdrive_date < timezone.now().date():
            raise ValidationError("Cannot book test drive for past dates")

        vehicle = get_object_or_404(Vehicle, id=data['vehicle_id'], is_active=True)

        TestDriveBooking.objects.create(
            customer=customer,
            vehicle=vehicle,
            testdrive_date=testdrive_date,
            description=data['description'],
            status='pending'
        )

        messages.success(request, 'Test drive booking created successfully! Please wait for confirmation.')
        return redirect('customers:showroom')

    except ValidationError as e:
        messages.error(request, str(e))
        return redirect('customers:showroom')
    except Exception as e:
        messages.error(request, f"An error occurred while booking the test drive: {str(e)}. Please try again.")
        return redirect('customers:showroom')

@login_required
def book_service(request):
    customer = get_object_or_404(Customer, user=request.user)
    
    if request.method != 'POST':
        messages.error(request, "Invalid request method.")
        return redirect('customers:showroom')
        
    try:
        data = {
            'vehicle_id': request.POST.get('vehicle_id'),
            'service_date': request.POST.get('service_date'),
            'description': request.POST.get('description', '').strip()
        }
        
        if not all(data.values()):
            raise ValidationError("All fields are required.")
        
        service_date = datetime.strptime(data['service_date'], '%Y-%m-%d').date()
        if service_date < timezone.now().date():
            raise ValidationError("Cannot book service for past dates")

        vehicle = get_object_or_404(Vehicle, id=data['vehicle_id'], is_active=True)

        ServiceBooking.objects.create(
            customer=customer,
            vehicle=vehicle,
            service_date=service_date,
            description=data['description'],
            status='pending'
        )

        messages.success(request, 'Service booking created successfully! Please wait for confirmation.')
        return redirect('customers:showroom')

    except ValidationError as e:
        messages.error(request, str(e))
        return redirect('customers:showroom')
    except Exception as e:
        messages.error(request, f"An error occurred while booking the service: {str(e)}. Please try again.")
        return redirect('customers:showroom')


@login_required(login_url='/login/')
@require_POST
def cancel_booking(request, booking_id):
    try:
        booking = get_object_or_404(
            Booking,
            id=booking_id,
            customer__user=request.user,
            status__in=['pending', 'confirmed']
        )

        if booking.booking_date < timezone.now().date():
            messages.error(request, "Cannot cancel past bookings.")
            return redirect('customers:bookslot')

        with transaction.atomic():
            booking.status = 'cancelled'  # Ensure this matches your model's choices
            booking.save()

            # Create cancellation notification
            Notification.objects.create(
                customer=booking.customer,
                title="Booking cancelled",
                message=f"Your booking for {booking.slot.station.name} (Slot {booking.slot.slot_number}) on {booking.booking_date} at {booking.start_time.strftime('%H:%M')} has been canceled.",
                booking=booking
            )

            # Update slot availability
            slot = booking.slot
            all_bookings = Booking.objects.filter(
                slot=slot,
                booking_date=booking.booking_date,
                status__in=['pending', 'confirmed']
            )
            if not all_bookings.exists():  # If no other bookings remain for this date
                slot.is_available = True
                slot.save()

            messages.success(request, "Booking canceled successfully.")

    except Booking.DoesNotExist:
        messages.error(request, "Booking not found or not cancellable.")
    except ValidationError as e:
        messages.error(request, str(e))
    except Exception as e:
        logger.error(f"Error canceling booking: {str(e)}", exc_info=True)
        messages.error(request, f"Error canceling booking: {str(e)}")

    return redirect('customers:bookslot')


@login_required
@require_POST
def cancel_service_booking(request, booking_id):
    try:
        booking = get_object_or_404(
            ServiceBooking, 
            id=booking_id, 
            customer__user=request.user,
            status__in=['pending', 'confirmed']
        )
        
        if booking.service_date <= timezone.now().date():
            raise ValidationError("Cannot cancel past or current day service bookings.")
        
        booking.status = 'cancelled'
        booking.save()
        
        messages.success(request, "Service booking cancelled successfully.")
        
    except ValidationError as e:
        messages.error(request, str(e))
    except Exception:
        messages.error(request, "Error cancelling service booking. Please try again.")
        
    return redirect('customers:dashboard')



gmaps = googlemaps.Client(key=settings.GOOGLE_MAPS_API_KEY)

def get_travel_info(user_lat, user_lon, station_lat, station_lon):
    try:
        result = gmaps.distance_matrix(
            origins=(user_lat, user_lon),
            destinations=(station_lat, station_lon),
            mode="driving",
            units="metric",
            departure_time="now"
        )
        if result['rows'][0]['elements'][0]['status'] == 'OK':
            distance = result['rows'][0]['elements'][0]['distance']['value'] / 1000  # km
            duration = result['rows'][0]['elements'][0]['duration']['value'] / 60  # minutes
            return distance, duration
        return None, None
    except Exception as e:
        print(f"Error calculating travel info: {e}")
        return None, None


def create_journey_notification(booking, user_lat, user_lon):
    try:
        gmaps = googlemaps.Client(key=settings.GOOGLE_MAPS_API_KEY)
        result = gmaps.distance_matrix(
            origins=(user_lat, user_lon),
            destinations=(booking.slot.station.latitude, booking.slot.station.longitude),
            mode="driving",
            units="metric",
            departure_time="now"
        )
        if result['rows'][0]['elements'][0]['status'] == 'OK':
            distance = result['rows'][0]['elements'][0]['distance']['value'] / 1000  # km
            duration = result['rows'][0]['elements'][0]['duration']['value'] / 60  # minutes
            start_time = datetime.combine(booking.booking_date, booking.start_time)
            leave_time = start_time - timedelta(minutes=(duration + 15))  # 15 min buffer
            current_time = datetime.now()

            if leave_time > current_time:
                # Calculate total minutes to leave using total_seconds
                total_seconds_to_leave = (leave_time - current_time).total_seconds()
                minutes_to_leave = total_seconds_to_leave / 60

                # Function to format time duration
                def format_duration(minutes):
                    minutes = int(round(minutes))
                    if minutes > 1440:  # More than 1 day
                        days = minutes // 1440
                        remaining_minutes = minutes % 1440
                        hours = remaining_minutes // 60
                        mins = remaining_minutes % 60
                        return f"{days} day{'s' if days > 1 else ''}, {hours} hour{'s' if hours > 1 else ''}, {mins} minute{'s' if mins != 1 else ''}"
                    elif minutes > 60:  # More than 1 hour
                        hours = minutes // 60
                        mins = minutes % 60
                        return f"{hours} hour{'s' if hours > 1 else ''}, {mins} minute{'s' if mins != 1 else ''}"
                    else:
                        return f"{minutes} minute{'s' if minutes != 1 else ''}"

                # Format both duration and time to leave
                duration_str = format_duration(duration)
                leave_str = format_duration(minutes_to_leave)

                message = f"Leave in {leave_str} to reach {booking.slot.station.name} ({distance:.1f} km, {duration_str} drive) for your booking at {booking.start_time.strftime('%H:%M')}."
                notification = Notification.objects.create(
                    customer=booking.customer,
                    title="Journey Reminder",
                    message=message,
                    booking=booking
                )
                # Optional email notification
                if booking.customer.email_notifications:
                    send_mail(
                        subject=notification.title,
                        message=notification.message,
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[booking.customer.user.email],
                        fail_silently=True
                    )
    except googlemaps.exceptions.ApiError as e:
        logger.error(f"Google Maps API error in journey notification: {str(e)}", exc_info=True)
    except Exception as e:
        logger.error(f"Error creating journey notification: {str(e)}", exc_info=True)


@login_required(login_url='/login/')
def mark_notification_read(request, notification_id):
    notification = get_object_or_404(Notification, id=notification_id, customer__user=request.user)
    notification.is_read = True
    notification.save()
    return JsonResponse({'status': 'success'})


@login_required(login_url='/login/')
def upcoming_bookings(request):
    customer = get_object_or_404(Customer, user=request.user)
    bookings = Booking.objects.filter(customer=customer, booking_date__gte=timezone.now().date(), status='confirmed').values('id', 'start_time', 'slot__station__name')
    return JsonResponse(list(bookings), safe=False)


@login_required(login_url='/login/')
def travel_info(request, booking_id, user_lat, user_lon):
    try:
        user_lat = float(user_lat)  # Convert string to float
        user_lon = float(user_lon)  # Convert string to float
    except ValueError:
        return JsonResponse({'error': 'Invalid latitude or longitude format'}, status=400)

    booking = get_object_or_404(Booking, id=booking_id, customer__user=request.user)
    distance, duration = get_travel_info(user_lat, user_lon, booking.slot.station.latitude, booking.slot.station.longitude)
    if distance is None or duration is None:
        return JsonResponse({'error': 'Unable to calculate travel info'}, status=500)
    
    leave_time = (datetime.combine(booking.booking_date, booking.start_time) - timedelta(minutes=duration + 15)).replace(tzinfo=None)
    leave_in_minutes = (leave_time - datetime.now()).total_seconds() / 60
    return JsonResponse({'distance': distance, 'duration': duration, 'leave_in_minutes': leave_in_minutes})


@login_required(login_url='/login/')
def create_notification(request):
    if request.method == 'POST':
        data = json.loads(request.body)
        customer = get_object_or_404(Customer, user=request.user)
        Notification.objects.create(
            customer=customer,
            title=data['title'],
            message=data['message'],
            booking_id=data.get('booking_id')
        )
        return JsonResponse({'status': 'success'})
    return JsonResponse({'status': 'error'}, status=400)


import uuid

@login_required(login_url='/login/')
def create_payment_notification(request, booking=None):
    customer = get_object_or_404(Customer, user=request.user)
    dummy_id = str(uuid.uuid4())[:8]
    if booking:
        message = f"Successfully confirmed your payment for booking at {booking.slot.station.name} (Slot {booking.slot.slot_number}) on {booking.booking_date} at {booking.start_time.strftime('%H:%M')}. Transaction ID: {dummy_id}"
    else:
        message = f"Successfully confirmed your payment is completed. Transaction ID: {dummy_id}"
    
    notification = Notification.objects.create(
        customer=customer,
        title="Payment Confirmed",
        message=message,
        booking=booking if booking else None
    )
    return JsonResponse({'status': 'success', 'message': message})