from django.http import JsonResponse


class AdminAppAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        admin_api = any(request.path.startswith(prefix) for prefix in [
            '/api/bids/', '/api/jobs/', '/api/clients/', '/api/inspectors/', '/api/bid-settings/', '/api/item-photos/', '/api/notifications/', '/api/notification-events/', '/api/messages/', '/api/message-events/',
        ])
        if admin_api and request.user.is_authenticated and not request.user.is_superuser:
            return JsonResponse({'error': 'Admin access required.'}, status=403)
        if request.path.startswith('/admin/') and request.user.is_authenticated and not request.user.is_superuser:
            return JsonResponse({'error': 'Admin access required.'}, status=403)
        return self.get_response(request)
