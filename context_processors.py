# ev_charging/context_processors.py

from django.conf import settings

def google_maps_api_key(request):
    return {'settings': settings}