class PrivateApiResponses:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith(("/api/v1/tickets/", "/api/v1/notifications/", "/api/v1/admin/")):
            response["Cache-Control"] = "private, no-store"
        return response
