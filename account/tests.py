from datetime import timedelta

from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from account.models import APIToken, Profile
from website.models import FarmMembership


class AuthSecurityTestCase(TestCase):
    def setUp(self):
        self.victim = User.objects.create_user(
            username="victim_admin",
            email="victim@example.com",
            password="VictimStrongPassword123!",
            first_name="علی",
            last_name="رضایی",
        )
        self.attacker = User.objects.create_user(
            username="attacker_user",
            email="attacker@example.com",
            password="AttackerPassword123!",
            first_name="کاربر",
            last_name="تستی",
        )

    def test_duplicate_email_never_bypasses_password_check(self):
        """Regression test: duplicate emails MUST still verify password."""
        User.objects.create_user(
            username="dup_user_1",
            email="shared@example.com",
            password="FirstPassword123!",
        )
        User.objects.create_user(
            username="dup_user_2",
            email="shared@example.com",
            password="SecondPassword123!",
        )
        # Wrong password must fail completely
        self.assertIsNone(authenticate(username="shared@example.com", password="WrongPassword!"))
        # Right password authenticates the matching user
        authed = authenticate(username="shared@example.com", password="SecondPassword123!")
        self.assertIsNotNone(authed)
        self.assertEqual(authed.username, "dup_user_2")

    def test_password_reset_blocks_idor_user_id_tampering(self):
        """Regression test: passing another user_id in POST cannot reset victim's password."""
        raw_token = Profile.issue_reset_token(self.attacker)

        # Raw token must never be stored in plaintext
        profile = Profile.objects.filter(user=self.attacker).first()
        self.assertNotEqual(profile.forget_password_token, raw_token)

        url = reverse("account:reset-password", kwargs={"token": raw_token})
        response = self.client.post(
            url,
            {
                "user_id": str(self.victim.id),  # Malicious tampered ID
                "password1": "NewValidPass987!",
                "password2": "NewValidPass987!",
            },
        )
        self.assertEqual(response.status_code, 302)

        # Victim password MUST remain completely untouched
        self.victim.refresh_from_db()
        self.assertTrue(self.victim.check_password("VictimStrongPassword123!"))
        self.assertFalse(self.victim.check_password("NewValidPass987!"))

        # Only the token owner's password changes
        self.attacker.refresh_from_db()
        self.assertTrue(self.attacker.check_password("NewValidPass987!"))

        # Token is single-use: replaying it must fail
        replay_resp = self.client.post(
            url,
            {"password1": "AnotherPass987!", "password2": "AnotherPass987!"},
        )
        self.assertRedirects(replay_resp, reverse("account:forget-password"))

    def test_expired_reset_token_is_rejected(self):
        raw_token = Profile.issue_reset_token(self.attacker)
        Profile.objects.filter(user=self.attacker).update(
            token_expires_at=timezone.now() - timedelta(minutes=5)
        )
        url = reverse("account:reset-password", kwargs={"token": raw_token})
        resp = self.client.get(url)
        self.assertRedirects(resp, reverse("account:forget-password"))

    def test_forget_password_prevents_enumeration_and_sends_dynamic_url(self):
        resp_missing = self.client.post(
            reverse("account:forget-password"),
            {"identifier": "nonexistent@example.com"},
        )
        self.assertRedirects(resp_missing, reverse("account:login"))
        self.assertEqual(len(mail.outbox), 0)

        resp_real = self.client.post(
            reverse("account:forget-password"),
            {"identifier": "victim@example.com"},
        )
        self.assertRedirects(resp_real, reverse("account:login"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/account/reset-password/", mail.outbox[0].body)
        self.assertNotIn("127.0.0.1:8000", mail.outbox[0].body)

    def test_signup_auto_provisions_isolated_farm(self):
        resp = self.client.post(
            reverse("account:signup"),
            {
                "first_name": "محمدجواد",
                "last_name": "زارع",
                "farm_name": "باغ سیب بهارستان",
                "username": "mjavad_demo",
                "email": "mjavad@example.com",
                "password1": "StrongOrchardPass99!",
                "password2": "StrongOrchardPass99!",
            },
        )
        self.assertRedirects(resp, reverse("account:login"))
        user = User.objects.get(username="mjavad_demo")
        membership = FarmMembership.objects.get(user=user)
        self.assertEqual(membership.role, FarmMembership.Role.OWNER)
        self.assertEqual(membership.farm.name, "باغ سیب بهارستان")

    def test_logout_requires_post(self):
        self.client.force_login(self.victim)
        resp_get = self.client.get(reverse("account:logout"))
        self.assertEqual(resp_get.status_code, 405)
        resp_post = self.client.post(reverse("account:logout"))
        self.assertRedirects(resp_post, reverse("account:login"))

    def test_api_token_is_hashed_and_authenticates(self):
        token_obj, raw_key = APIToken.create_for_user(self.victim, name="Mobile App")
        self.assertNotEqual(token_obj.key_hash, raw_key)
        self.assertEqual(APIToken.authenticate_raw_key(raw_key).pk, token_obj.pk)
        self.assertIsNone(APIToken.authenticate_raw_key("orch_invalid_key"))
