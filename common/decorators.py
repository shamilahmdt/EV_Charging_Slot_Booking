import json
from django.http import HttpResponse, HttpResponseRedirect
from django.urls import reverse

def allow_manager(function):
    def wrapper(request, *args, **kwargs):
        current_user = request.user
        if not current_user.is_manager:
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                response_data = {
                    "status": "error",
                    "title": "Unauthorized Access",
                    "message": "You can't perform this action"
                }
                return HttpResponse(json.dumps(response_data), content_type="application/json")
            else:
                return HttpResponseRedirect(reverse("logout"))  # Global logout
        return function(request, *args, **kwargs)
    return wrapper

def allow_customer(function):
    def wrapper(request, *args, **kwargs):
        current_user = request.user
        if not current_user.is_customer:
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                response_data = {
                    "status": "error",
                    "title": "Unauthorized Access",
                    "message": "You can't perform this action"
                }
                return HttpResponse(json.dumps(response_data), content_type="application/json")
            else:
                return HttpResponseRedirect(reverse("logout"))  # Global logout
        return function(request, *args, **kwargs)
    return wrapper

def allow_station(function):
    def wrapper(request, *args, **kwargs):
        current_user = request.user
        if not current_user.is_station:
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                response_data = {
                    "status": "error",
                    "title": "Unauthorized Access",
                    "message": "You can't perform this action"
                }
                return HttpResponse(json.dumps(response_data), content_type="application/json")
            else:
                return HttpResponseRedirect(reverse("logout"))  # Global logout
        return function(request, *args, **kwargs)
    return wrapper

def allow_showroom(function):
    def wrapper(request, *args, **kwargs):
        current_user = request.user
        if not current_user.is_showroom:
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                response_data = {
                    "status": "error",
                    "title": "Unauthorized Access",
                    "message": "You can't perform this action"
                }
                return HttpResponse(json.dumps(response_data), content_type="application/json")
            else:
                return HttpResponseRedirect(reverse("logout"))  # Global logout
        return function(request, *args, **kwargs)
    return wrapper