from django.db import models
from django.utils import timezone
from common.models import CommonModel
from users.models import User
from django.db import models
from django.utils import timezone
from django.core.exceptions import ValidationError

# showrooms/models.py
from django.db import models
from django.utils import timezone
from django.core.exceptions import ValidationError
from users.models import User
from common.models import CommonModel


class Showroom(CommonModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='managed_showrooms')
    name = models.CharField(max_length=255)
    location = models.CharField(max_length=255)
    showroom_image = models.ImageField(
        upload_to='showrooms/', 
        null=True, 
        blank=True,
        help_text="Upload an image of your showroom (optional)."
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'showroom_showrooms'
        verbose_name = 'showroom'
        verbose_name_plural = 'showrooms'
        ordering = ["-id"]

    def __str__(self):
        return f"{self.name} - {self.location}"

    def clean(self):
        if self.showroom_image:
            # Optional: Add validation for image size or type
            if self.showroom_image.size > 5 * 1024 * 1024:  # 5MB limit
                raise ValidationError("Image file too large (max 5MB).")
            

class Vehicle(CommonModel):
    showroom = models.ForeignKey(Showroom, on_delete=models.CASCADE, related_name='vehicles')
    name = models.CharField(max_length=255)
    model = models.CharField(max_length=255)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    description = models.TextField()
    image = models.ImageField(upload_to='vehicles/', null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_deleted = models.BooleanField(default=False)
    is_test_drive_available = models.BooleanField(default=True)

    class Meta:
        db_table = 'showroom_vehicles'
        ordering = ['name']

    def __str__(self):
        return f"{self.name} - {self.model}"

class ServiceBooking(CommonModel):
    BOOKING_STATUS = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled')
    ]

    customer = models.ForeignKey('customers.Customer', on_delete=models.CASCADE, related_name='service_bookings')
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='service_bookings')
    service_date = models.DateField()
    description = models.TextField()
    status = models.CharField(max_length=20, choices=BOOKING_STATUS, default='pending')
    
    class Meta:
        db_table = 'showroom_service_bookings'
        ordering = ['-service_date']

    def __str__(self):
        return f"Service for {self.customer.user.email} - {self.vehicle.name}"

    def clean(self):
        if self.service_date < timezone.now().date():
            raise ValidationError("Cannot book service for past dates")
        

class TestDriveBooking(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]

    customer = models.ForeignKey('customers.Customer', on_delete=models.CASCADE, related_name='testdrive_bookings')
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='testdrive_bookings')
    testdrive_date = models.DateField()
    description = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_datetime = models.DateTimeField(auto_now_add=True)
    updated_datetime = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'showroom_testdrive_bookings'  # Updated table name to reflect app
        ordering = ['-created_datetime']

    def __str__(self):
        return f"Test Drive for {self.vehicle.name} by {self.customer.user.email}"

    def clean(self):
        if self.testdrive_date < timezone.now().date():
            raise ValidationError("Cannot book test drive for past dates")