"""El token de admin se verifica igual que en search-service, con su secreto."""

import hashlib

from django.core import signing
from django.test import SimpleTestCase, override_settings

from apps.shared.admin_token import (
    ADMIN_TOKEN_SALT,
    is_valid_admin_token,
)

SECRET = "search-service-django-secret"
USER = "centinela-admin"
PASSWORD = "shared-secret"


def _fingerprint(user=USER, password=PASSWORD):
    return hashlib.sha256(f"{user}:{password}".encode()).hexdigest()[:16]


def _token(user=USER, password=PASSWORD, secret=SECRET, **extra):
    payload = {"role": "admin", "fp": _fingerprint(user, password)}
    payload.update(extra)
    return signing.dumps(payload, key=secret, salt=ADMIN_TOKEN_SALT)


@override_settings(
    ADMIN_CENTINELA=USER,
    PASSWORD_CENTINELA=PASSWORD,
    ADMIN_TOKEN_SECRET=SECRET,
    ADMIN_TOKEN_MAX_AGE_SECONDS="",
)
class AdminTokenTests(SimpleTestCase):
    def test_acepta_un_token_firmado_como_search_service(self):
        self.assertTrue(is_valid_admin_token(_token()))

    def test_rechaza_otro_secreto_otra_clave_o_basura(self):
        self.assertFalse(is_valid_admin_token(_token(secret="otro-secreto")))
        self.assertFalse(is_valid_admin_token(_token(password="otra")))
        self.assertFalse(is_valid_admin_token("no-es-un-token"))
        self.assertFalse(is_valid_admin_token(""))

    def test_rechaza_un_rol_distinto(self):
        bad = signing.dumps(
            {"role": "user", "fp": _fingerprint()}, key=SECRET, salt=ADMIN_TOKEN_SALT
        )
        self.assertFalse(is_valid_admin_token(bad))
