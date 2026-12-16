from rest_framework import serializers
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.views import exception_handler as default_exception_handler


class FieldErrorSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()


class ErrorSerializer(serializers.Serializer):
    code = serializers.CharField()
    detail = serializers.CharField()
    fields = serializers.DictField(child=FieldErrorSerializer(many=True))


class RequestError(APIException):
    def __init__(self, status_code, code, detail):
        self.status_code = status_code
        super().__init__(detail, code=code)


def exception_handler(exc, context):
    response = default_exception_handler(exc, context)
    if response is None:
        return None

    fields = {}
    if isinstance(exc, ValidationError):
        entries = response.data if isinstance(response.data, dict) else {"non_field_errors": response.data}
        fields = {
            field: [
                {"code": getattr(error, "code", "invalid"), "message": str(error)}
                for error in (errors if isinstance(errors, list) else [errors])
            ]
            for field, errors in entries.items()
        }
        code, detail = "validation_error", "Invalid request."
    else:
        detail = response.data.get("detail", "Request failed.")
        code = getattr(detail, "code", "request_failed")
        if code == "throttled":
            code = "rate_limited"
    response.data = {"code": code, "detail": str(detail), "fields": fields}
    return response
