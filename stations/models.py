from common.models import CommonModel
from django.db import models
from django.utils import timezone
from django.core.exceptions import ValidationError
from users.models import User
from django.core.validators import MinValueValidator

class Station(CommonModel):  
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='managed_stations')
    name = models.CharField(max_length=255)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    location = models.CharField(max_length=255)
    total_slots = models.PositiveIntegerField(
        default=0,
        validators=[MinValueValidator(1, message="Station must have at least one slot")]
    )
    is_active = models.BooleanField(default=True)
    image = models.ImageField(upload_to='station_images/', null=True, blank=True)
    description = models.TextField(blank=True)
    opening_time = models.TimeField(default='06:00')
    closing_time = models.TimeField(default='22:00')
    contact_number = models.CharField(max_length=15, blank=True)
    email = models.EmailField(blank=True)

    class Meta:
        db_table = 'station_stations'
        verbose_name = 'station'
        verbose_name_plural = 'stations'
        ordering = ["-id"]
        indexes = [
            models.Index(fields=['is_active']),
            models.Index(fields=['name']),
            models.Index(fields=['location']),
        ]

    def __str__(self):
        return f"{self.name} - {self.location}"

    def clean(self):
        if self.total_slots < 1:
            raise ValidationError("Total slots must be at least 1")
        if self.opening_time >= self.closing_time:
            raise ValidationError("Opening time must be before closing time")

    def get_available_slots(self):
        return self.slots.filter(is_available=True).count()
    
    def get_active_bookings(self):
        return self.slots.filter(
            bookings__booking_date__gte=timezone.now().date(),
            bookings__status__in=['pending', 'confirmed']
        ).select_related('bookings')

    def get_today_bookings(self):
        return self.slots.filter(
            bookings__booking_date=timezone.now().date()
        ).select_related('bookings')

    def is_open(self):
        now = timezone.localtime().time()
        return self.opening_time <= now <= self.closing_time

class Slot(CommonModel):
    SLOT_TYPE_CHOICES = [
        ('standard', 'Standard'),
        ('fast', 'Fast Charging'),
        ('super', 'Super Fast Charging'),
    ]

    station = models.ForeignKey(Station, on_delete=models.CASCADE, related_name='slots')
    slot_number = models.PositiveIntegerField()
    slot_type = models.CharField(max_length=20, choices=SLOT_TYPE_CHOICES, default='standard')
    is_available = models.BooleanField(default=True)
    power_output = models.PositiveIntegerField(help_text="Power output in kW", default=0)
    maintenance_mode = models.BooleanField(default=False)
    last_maintenance_date = models.DateField(null=True, blank=True)
    charge_per_30min = models.DecimalField(
        max_digits=6, 
        decimal_places=2, 
        default=25.00, 
        null=True, 
        blank=True, 
        validators=[MinValueValidator(0.01, "Charge must be at least ₹0.01 per 30 minutes")],
        help_text="Charge per 30 minutes in INR"
    )
    
    class Meta:
        db_table = 'station_slots'
        unique_together = ('station', 'slot_number')
        ordering = ['slot_number']
        indexes = [
            models.Index(fields=['is_available']),
            models.Index(fields=['slot_type']),
        ]

    def __str__(self):
        return f"{self.get_slot_type_display()} Slot {self.slot_number} at {self.station.name}"

    def clean(self):
        if self.slot_number > self.station.total_slots:
            raise ValidationError(
                f"Slot number cannot be greater than station's total slots ({self.station.total_slots})"
            )
        if self.maintenance_mode:
            self.is_available = False
        if self.charge_per_30min is not None and self.charge_per_30min < 0:
            raise ValidationError("Charge per 30 minutes cannot be negative.")
        
    def get_current_booking(self):
        now = timezone.now()
        return self.bookings.filter(
            booking_date=now.date(),
            start_time__lte=now.time(),
            end_time__gte=now.time(),
            status__in=['confirmed', 'pending']
        ).first()

    def get_today_bookings(self):
        return self.bookings.filter(
            booking_date=timezone.now().date()
        ).order_by('start_time')

    def schedule_maintenance(self, date=None):
        self.maintenance_mode = True
        self.is_available = False
        self.last_maintenance_date = date or timezone.now().date()
        self.save()

        
class Booking(CommonModel):
    BOOKING_STATUS = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled')
    ]

    PAYMENT_STATUS = [
        ('pending', 'Pending'),
        ('completed', 'Completed'),
        ('refunded', 'Refunded')
    ]

    customer = models.ForeignKey('customers.Customer', on_delete=models.CASCADE, related_name='bookings')
    slot = models.ForeignKey(Slot, on_delete=models.CASCADE, related_name='bookings')
    booking_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    status = models.CharField(max_length=20, choices=BOOKING_STATUS, default='pending')
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS, default='pending')
    notes = models.TextField(blank=True, null=True)
    vehicle_number = models.CharField(max_length=20, blank=True)
    charge_percentage_start = models.PositiveIntegerField(null=True, blank=True)
    charge_percentage_end = models.PositiveIntegerField(null=True, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=50.00)  # Fixed 50 rupees

    class Meta:
        db_table = 'station_bookings'
        ordering = ['-booking_date', '-start_time']
        indexes = [
            models.Index(fields=['booking_date', 'status']),
            models.Index(fields=['payment_status']),
        ]

    def __str__(self):
        return f"Booking for {self.customer} at {self.slot.station.name} - {self.booking_date}"

    def clean(self):
        if self.booking_date < timezone.now().date():
            raise ValidationError("Cannot book slots for past dates")
        
        if self.start_time >= self.end_time:
            raise ValidationError("End time must be after start time")

        station = self.slot.station
        if not (station.opening_time <= self.start_time <= station.closing_time and
                station.opening_time <= self.end_time <= station.closing_time):
            raise ValidationError(f"Booking time must be between {station.opening_time} and {station.closing_time}")

        conflicting_bookings = Booking.objects.filter(
            slot=self.slot,
            booking_date=self.booking_date,
            status__in=['pending', 'confirmed']
        ).exclude(id=self.id)

        for booking in conflicting_bookings:
            if (self.start_time < booking.end_time and 
                self.end_time > booking.start_time):
                raise ValidationError("This slot is already booked for the selected time")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def duration(self):
        start = timezone.datetime.combine(timezone.now().date(), self.start_time)
        end = timezone.datetime.combine(timezone.now().date(), self.end_time)
        return (end - start).seconds / 3600
    
    def can_cancel(self):
        return (
            self.booking_date > timezone.now().date() and 
            self.status in ['pending', 'confirmed']
        )

    def complete_booking(self, charge_percentage_end):
        self.status = 'completed'
        self.charge_percentage_end = charge_percentage_end
        self.payment_status = 'completed'
        self.slot.is_available = True
        self.slot.save()
        self.save()

    def confirm_booking(self):
        """Confirm booking after payment"""
        if self.payment_status == 'completed':
            self.status = 'confirmed'
            self.slot.is_available = False  # Ensure slot remains unavailable
            self.slot.save()
            self.save()
        else:
            raise ValidationError("Payment must be completed to confirm booking.")
        