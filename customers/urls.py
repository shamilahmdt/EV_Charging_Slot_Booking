from django.urls import  path, register_converter
from .converters import FloatConverter
from . import views

register_converter(FloatConverter, 'float')


app_name = 'customers'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('index/', views.index, name='index'),
    path('login/', views.login, name='login'),
    path('signup/', views.signup, name='signup'),
    path('profile/', views.profile, name='profile'),

    path('showroom/', views.showroom, name='showroom'),
    path('payment/<str:booking_ids>/', views.process_payment, name='process_payment'),
    path('bookslot/', views.bookslot, name='bookslot'),
    path('slotdetails/', views.slotdetails, name='slotdetails'),
    path('slotdetails/<int:booking_id>/', views.slot_booking_detail, name='slot_booking_detail'),
    path('get-available-slots/<int:station_id>/<str:date>/', views.get_available_slots, name='get_available_slots'),
    path('book-service/', views.book_service, name='book_service'),
    path('book_test_drive/', views.book_test_drive, name='book_test_drive'),
    path('cancel-booking/<int:booking_id>/', views.cancel_booking, name='cancel_booking'),
    path('cancel-service-booking/<int:booking_id>/', views.cancel_service_booking, name='cancel_service_booking'),

    path('upcoming-bookings/', views.upcoming_bookings, name='upcoming_bookings'),
    path('travel-info/<int:booking_id>/<float:user_lat>/<float:user_lon>/', views.travel_info, name='travel_info'),    
    path('create-notification/', views.create_notification, name='create_notification'),
    path('mark-notification-read/<int:notification_id>/', views.mark_notification_read, name='mark_notification_read'),
    path('create-payment-notification/', views.create_payment_notification, name='create_payment_notification'),

]
