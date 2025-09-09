from django.urls import path
from . import views

app_name = 'showrooms'

urlpatterns = [
    path('', views.index, name='index'),
    path('login/', views.login, name='login'),
    path('signup/', views.signup, name='signup'),
    path('vehicle/add/', views.add_vehicle, name='add_vehicle'),
    path('vehicle/<int:vehicle_id>/edit/', views.edit_vehicle, name='edit_vehicle'),
    path('vehicle/<int:vehicle_id>/delete/', views.delete_vehicle, name='delete_vehicle'),
    path('testdrive/<int:booking_id>/update/', views.update_testdrive_status, name='update_testdrive_status'),
    path('service/<int:booking_id>/update/', views.update_service_status, name='update_service_status'),
    path('vehicle/<int:vehicle_id>/toggle_test_drive/', views.toggle_test_drive_availability, name='toggle_test_drive_availability'),
]
