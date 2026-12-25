from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from config.factories import make_user_with_key

from .models import APIKey

User = get_user_model()

INVOICE_LIST_URL = "/api/billing/invoices/"


class APIKeyModelTests(TestCase):
    def test_hash_matches_known_sha256_value(self):
        self.assertEqual(
            APIKey.hash_key("abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        )

    def test_create_for_user_saves_only_the_hash(self):
        user = User.objects.create_user(username="alice", password="pass12345")

        api_key, raw_key = APIKey.create_for_user(user, "my key")

        self.assertTrue(raw_key.startswith("sk_"))
        self.assertEqual(api_key.prefix, raw_key[:8])
        self.assertEqual(len(api_key.key_hash), 64)
        self.assertEqual(api_key.key_hash, APIKey.hash_key(raw_key))
        self.assertFalse(APIKey.objects.filter(key_hash=raw_key).exists())


class APIKeyAuthenticationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user, self.api_key, self.raw_key = make_user_with_key(
            "alice", subscribe=False
        )

    def get_invoices(self, key=None):
        if key is None:
            return self.client.get(INVOICE_LIST_URL)
        return self.client.get(INVOICE_LIST_URL, HTTP_X_API_KEY=key)

    def test_missing_key_gives_401(self):
        response = self.get_invoices()

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response["WWW-Authenticate"], "X-API-Key")

    def test_wrong_key_gives_401(self):
        response = self.get_invoices("sk_this_key_does_not_exist")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "Invalid or revoked API key.")

    def test_revoked_key_gives_401(self):
        self.api_key.is_active = False
        self.api_key.save()

        response = self.get_invoices(self.raw_key)

        self.assertEqual(response.status_code, 401)

    def test_disabled_user_gives_401(self):
        self.user.is_active = False
        self.user.save()

        response = self.get_invoices(self.raw_key)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "User account is disabled.")

    def test_valid_key_works_and_updates_last_used(self):
        self.assertIsNone(self.api_key.last_used_at)

        response = self.get_invoices(self.raw_key)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])
        self.api_key.refresh_from_db()
        self.assertIsNotNone(self.api_key.last_used_at)