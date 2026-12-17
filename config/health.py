from django.http import JsonResponse

def salud(request):
    return JsonResponse({
        "servicio": "helpdesk",
        "https": request.is_secure(),
        "host": request.get_host(),
    })
