from uuid import uuid4

from django.conf import settings


COOKIE = "ticketing_faq_voter"
SALT = "faq-guest-voter"
MAX_AGE = 365 * 24 * 60 * 60
PATH = "/api/v1/faq/"


def guest_voter(request):
    return request.get_signed_cookie(COOKIE, None, salt=SALT, max_age=MAX_AGE)


def set_guest_voter(response, voter=None):
    response.set_signed_cookie(
        COOKIE, voter or str(uuid4()), salt=SALT, max_age=MAX_AGE, path=PATH,
        httponly=True, secure=settings.SESSION_COOKIE_SECURE, samesite="Strict",
    )
