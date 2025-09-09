from django.urls import path
from . import views

app_name = 'stations'

app_name = 'stations'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('login/', views.station_login, name='login'),
    path('signup/', views.station_signup, name='signup'),
    path('profile/', views.station_profile, name='profile'),
    path('slots/', views.manage_slots, name='manage_slots'),
    path('slot/<int:slot_id>/', views.slot_details, name='slot_details'),
    path('booking/<int:booking_id>/update/', views.update_booking_status, name='update_booking_status'),
    path('calendar/', views.booking_calendar, name='booking_calendar'),
]