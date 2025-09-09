from django.db import models

from common.models import CommonModel
from users.models import User


class Customer(CommonModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    vehicle = models.CharField(max_length=255, blank=True, null=True)
    email_notifications = models.BooleanField(default=False)

    class Meta:
        db_table = 'customer_customers'
        verbose_name = 'customer'
        verbose_name_plural = 'customers'
        ordering = ["-id"]
        
    def __str__(self):
        return self.user.email
    

class Notification(models.Model):
    customer = models.ForeignKey('Customer', on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=100)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)
    booking = models.ForeignKey('stations.Booking', on_delete=models.SET_NULL, null=True, blank=True)  # Optional link to booking

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} - {self.customer.user.username}"