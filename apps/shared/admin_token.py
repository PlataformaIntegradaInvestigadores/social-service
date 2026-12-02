"""Sesión de administración compartida con search-service.

``LoginView`` de search-service firma ``X-Admin-Token`` con su
``DJANGO_SECRET_KEY`` y la sal ``centinela.admin-token``. El payload incluye
una huella de ``ADMIN_CENTINELA`` / ``PASSWORD_CENTINELA``. social-service no
puede importar ese módulo: repite la misma comprobación.

``ADMIN_TOKEN_SECRET`` tiene que ser el ``DJANGO_SECRET_KEY`` de
search-service. No sirve el ``SECRET_KEY`` de este servicio.
"""

import base64
import binascii
import hashlib
import hmac
import os

from django.conf import settings
from django.core import signing
from rest_framework.permissions import BasePermission

ADMIN_TOKEN_HEADER = "HTTP_X_ADMIN_TOKEN"
ADMIN_TOKEN_SALT = "centinela.admin-token"
ADMIN_TOKEN_DEFAULT_MAX_AGE = 8 * 60 * 60


def admin_token_max_age() -> int:
    raw = getattr(settings, "ADMIN_TOKEN_MAX_AGE_SECONDS", "") or os.environ.get(
        "ADMIN_TOKEN_MAX_AGE_SECONDS", ""
    )
    return (
        int(raw) if str(raw).isdigit() and int(raw) > 0 else ADMIN_TOKEN_DEFAULT_MAX_AGE
    )


def _credentials_fingerprint() -> str | None:
    admin = settings.ADMIN_CENTINELA
    password = settings.PASSWORD_CENTINELA
    if not admin or not password:
        return None
    return hashlib.sha256(f"{admin}:{password}".encode()).hexdigest()[:16]


def admin_actor_id() -> str:
    """Identidad que se guarda en hatespeech como quien decide. Es el usuario
    de la clave compartida, no un id de identity-service."""
    return settings.ADMIN_CENTINELA


def is_valid_admin_token(token: str) -> bool:
    secret = settings.ADMIN_TOKEN_SECRET
    expected = _credentials_fingerprint()
    if not token or not secret or expected is None:
        return False
    try:
        data = signing.loads(
            token, key=secret, salt=ADMIN_TOKEN_SALT, max_age=admin_token_max_age()
        )
    except signing.BadSignature:
        return False
    fingerprint = str(data.get("fp") or "")
    return data.get("role") == "admin" and hmac.compare_digest(fingerprint, expected)


class IsCentinelaAdmin(BasePermission):
    """La misma puerta que ``IsCentinelaAdmin`` de search-service.

    Acepta ``X-Admin-Token`` o HTTP Basic con el par de la clave compartida.
    No exige el JWT de un usuario de Centinela: el login de admin es aparte.
    """

    message = "Admin credentials required."

    def has_permission(self, request, view) -> bool:
        token = request.META.get(ADMIN_TOKEN_HEADER, "")
        if token and is_valid_admin_token(token):
            return True
        return self._has_valid_basic_credentials(request)

    @staticmethod
    def _has_valid_basic_credentials(request) -> bool:
        admin_centinela = settings.ADMIN_CENTINELA
        password_centinela = settings.PASSWORD_CENTINELA
        if not admin_centinela or not password_centinela:
            return False

        auth_header = request.META.get("HTTP_AUTHORIZATION", "")
        scheme, _, credentials = auth_header.partition(" ")
        if scheme.lower() != "basic" or not credentials:
            return False

        try:
            decoded = base64.b64decode(credentials).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            return False

        username, _, password = decoded.partition(":")
        return hmac.compare_digest(username, admin_centinela) and hmac.compare_digest(
            password, password_centinela
        )
