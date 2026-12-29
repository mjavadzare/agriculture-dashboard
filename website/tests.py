from decimal import Decimal
import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from account.models import APIToken
from website.models import (
    ActivityLog,
    Card,
    FarmMembership,
    FinancialTransaction,
    Parcel,
    Project,
    Worker,
)
from website.services import create_financial_transaction, ensure_user_has_farm, fetch_farm_weather


class CommercialMultiTenancyAndApiTests(TestCase):
    def setUp(self):
        self.owner_a = User.objects.create_user(
            username="owner_a",
            email="a@orchard.test",
            password="StrongPasswordA1!",
            first_name="محمدجواد",
            last_name="زارع",
        )
        self.owner_b = User.objects.create_user(
            username="owner_b",
            email="b@orchard.test",
            password="StrongPasswordB1!",
            first_name="سارا",
            last_name="احمدی",
        )
        self.worker_user = User.objects.create_user(
            username="field_worker",
            email="worker@orchard.test",
            password="StrongPasswordW1!",
        )

        self.farm_a = ensure_user_has_farm(self.owner_a, preferred_name="باغ سرو")
        self.farm_b = ensure_user_has_farm(self.owner_b, preferred_name="باغ احمدی")
        FarmMembership.objects.create(
            farm=self.farm_a,
            user=self.worker_user,
            role=FarmMembership.Role.WORKER,
            is_active=True,
        )

        self.worker_a = Worker.objects.create(
            farm=self.farm_a,
            name="حسن رضایی",
            skill="هرس‌کار",
            salary=Decimal("650000"),
            phone="09153841122",
            status=True,
        )
        self.card_a = Card.objects.create(
            farm=self.farm_a,
            name="حساب اصلی باغ سرو",
            bank_name="ملت",
            card_number="6104337845947852",
            budget=Decimal("10000000"),
            is_primary=True,
        )
        self.project_a = Project.objects.create(
            farm=self.farm_a,
            name="سمپاشی بهاره سیب",
            budget=Decimal("3200000"),
            work_hours=Decimal("12.5"),
            completion=65,
        )

    def test_phone_preserves_leading_zero_and_card_is_masked(self):
        self.worker_a.refresh_from_db()
        self.assertEqual(self.worker_a.phone, "09153841122")

        self.card_a.refresh_from_db()
        self.assertEqual(self.card_a.card_last4, "7852")
        self.assertEqual(self.card_a.card_number, "•••• •••• •••• 7852")
        self.assertNotIn("61043378", self.card_a.card_number)

    def test_strict_cross_tenant_isolation_on_web_views(self):
        """Owner B must NEVER see, edit, delete, or switch into Owner A's farm data."""
        self.client.force_login(self.owner_b)

        # Dashboard and Tables must not leak Farm A records
        dash_resp = self.client.get(reverse("website:dashboard"))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertNotContains(dash_resp, "سمپاشی بهاره سیب")

        tables_resp = self.client.get(reverse("website:tables"))
        self.assertEqual(tables_resp.status_code, 200)
        self.assertNotContains(tables_resp, "حسن رضایی")

        # Direct object edit/delete attempts against Farm A return 404
        edit_resp = self.client.get(reverse("website:worker-edit", kwargs={"pk": self.worker_a.pk}))
        self.assertEqual(edit_resp.status_code, 404)

        del_resp = self.client.post(reverse("website:project-delete", kwargs={"pk": self.project_a.pk}))
        self.assertEqual(del_resp.status_code, 404)
        self.assertTrue(Project.objects.filter(pk=self.project_a.pk).exists())

        # Attempting to switch session to Farm A must be forbidden (403)
        switch_resp = self.client.post(reverse("website:farm-switch"), {"farm_id": self.farm_a.id})
        self.assertEqual(switch_resp.status_code, 403)

    def test_rbac_blocks_worker_from_financial_mutations(self):
        self.client.force_login(self.worker_user)
        # Switch to Farm A where worker_user has WORKER role
        self.client.post(reverse("website:farm-switch"), {"farm_id": self.farm_a.id})

        resp = self.client.post(
            reverse("website:transaction-create"),
            {
                "tx_type": "expense",
                "category": "wages",
                "title": "تراکنش غیرمجاز",
                "amount": "500000",
                "card": self.card_a.id,
            },
        )
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(FinancialTransaction.objects.filter(farm=self.farm_a).count(), 0)

    def test_atomic_financial_transaction_updates_card_balance_and_analytics(self):
        create_financial_transaction(
            farm=self.farm_a,
            actor=self.owner_a,
            tx_type=FinancialTransaction.TxType.INCOME,
            category=FinancialTransaction.Category.SALE,
            title="فروش سیب قرمز",
            amount=Decimal("20000000"),
            card=self.card_a,
        )
        create_financial_transaction(
            farm=self.farm_a,
            actor=self.owner_a,
            tx_type=FinancialTransaction.TxType.EXPENSE,
            category=FinancialTransaction.Category.PESTICIDE,
            title="خرید سم",
            amount=Decimal("2500000"),
            card=self.card_a,
        )

        self.card_a.refresh_from_db()
        # 10,000,000 + 20,000,000 - 2,500,000 = 27,500,000
        self.assertEqual(self.card_a.budget, Decimal("27500000"))
        self.assertGreaterEqual(ActivityLog.objects.filter(farm=self.farm_a, category="finance").count(), 2)

        # Verify CSV export includes only Farm A data
        self.client.force_login(self.owner_a)
        csv_resp = self.client.get(reverse("website:export-transactions-csv"))
        self.assertEqual(csv_resp.status_code, 200)
        body = csv_resp.content.decode("utf-8-sig")
        self.assertIn("فروش سیب قرمز", body)
        self.assertIn("خرید سم", body)

    def test_weather_service_resilience_and_gdd(self):
        weather_ctx = fetch_farm_weather(self.farm_a)
        self.assertIn("weather", weather_ctx)
        self.assertIn("daily_gdd", weather_ctx)
        self.assertGreaterEqual(weather_ctx["daily_gdd"], 0.0)
        self.assertIn("spraying_advisory", weather_ctx)

    def test_django_ninja_openapi_and_bearer_tenant_isolation(self):
        # Public health check & OpenAPI schema
        health = self.client.get("/api/v1/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["status"], "ok")

        schema = self.client.get("/api/openapi.json")
        self.assertEqual(schema.status_code, 200)
        self.assertIn("/api/v1/workers", schema.json()["paths"])

        # Mint Bearer tokens for Owner A and Owner B
        _, token_a = APIToken.create_for_user(self.owner_a, name="A Mobile")
        _, token_b = APIToken.create_for_user(self.owner_b, name="B Mobile")
        headers_a = {"HTTP_AUTHORIZATION": f"Bearer {token_a}"}
        headers_b = {"HTTP_AUTHORIZATION": f"Bearer {token_b}"}

        # Owner A lists workers and creates a parcel via API
        res_workers_a = self.client.get("/api/v1/workers", **headers_a)
        self.assertEqual(res_workers_a.status_code, 200)
        self.assertEqual(len(res_workers_a.json()), 1)

        res_parcel = self.client.post(
            "/api/v1/parcels",
            data=json.dumps({"name": "قطعه شمالی", "crop_type": "سیب قرمز", "area_hectares": "1.75", "tree_count": 420}),
            content_type="application/json",
            **headers_a,
        )
        self.assertEqual(res_parcel.status_code, 201)
        self.assertTrue(Parcel.objects.filter(farm=self.farm_a, name="قطعه شمالی").exists())

        # Owner B sees 0 workers and gets 403 when spoofing X-Farm-ID for Farm A
        res_workers_b = self.client.get("/api/v1/workers", **headers_b)
        self.assertEqual(res_workers_b.status_code, 200)
        self.assertEqual(len(res_workers_b.json()), 0)

        res_spoof = self.client.get(
            "/api/v1/workers",
            HTTP_X_FARM_ID=str(self.farm_a.id),
            **headers_b,
        )
        self.assertEqual(res_spoof.status_code, 403)


class MultilingualI18nTests(TestCase):
    """Verify full 9-language UI localization, RTL/LTR flipping, numerals, and climate advisories."""

    EXPECTED_LANGUAGES = [
        ("fa", "rtl", "ورود به دفتر کل باغستان", "پیشخوان", "رصدخانه اقلیمی"),
        ("en", "ltr", "Sign In to Estate Ledger", "Dashboard", "Climate Observatory"),
        ("ar", "rtl", "تسجيل الدخول إلى السجل المالي للبستان", "لوحة التحكم", "مرصد المناخ"),
        ("de", "ltr", "Beim Gutsbuch anmelden", "Dashboard", "Klima-Observatorium"),
        ("fr", "ltr", "Connexion au Grand Livre du Domaine", "Tableau de bord", "Observatoire Climatique"),
        ("nl", "ltr", "Inloggen bij het landgoedgrootboek", "Dashboard", "Klimaatobservatorium"),
        ("zh-hans", "ltr", "登录庄园总账", "仪表盘", "气候观测站"),
        ("ja", "ltr", "農園台帳にサインイン", "ダッシュボード", "気象観測所"),
        ("ko", "ltr", "농원 원장 로그인", "대시보드", "기후 관측소"),
    ]

    def setUp(self):
        self.user = User.objects.create_user(
            username="i18n_owner",
            email="i18n@orchard.test",
            password="StrongI18nPassword1!",
            first_name="محمدجواد",
            last_name="زارع",
        )
        self.farm = ensure_user_has_farm(self.user, preferred_name="Heritage Orchard")

    def test_all_nine_languages_render_with_correct_direction_and_translations(self):
        set_lang_url = reverse("set_language")
        login_url = reverse("account:login")
        dashboard_url = reverse("website:dashboard")
        weather_url = reverse("website:weather")
        iot_url = reverse("iot:hub")
        copilot_url = reverse("agent:copilot")

        for lang_code, expected_dir, login_text, nav_dash, nav_weather in self.EXPECTED_LANGUAGES:
            with self.subTest(language=lang_code):
                # 1. Anonymous user switches language and views Sign In
                self.client.logout()
                res_set = self.client.post(set_lang_url, {"language": lang_code, "next": login_url})
                self.assertEqual(res_set.status_code, 302)

                res_login = self.client.get(login_url)
                self.assertEqual(res_login.status_code, 200)
                self.assertContains(res_login, f'<html lang="{lang_code}" dir="{expected_dir}">')
                self.assertContains(res_login, 'id="languageSwitcherSelect"')
                self.assertContains(res_login, login_text)

                # 2. Authenticated user views Dashboard, Climate Observatory, IoT Hub, and AI Copilot
                self.client.force_login(self.user)
                res_dash = self.client.get(dashboard_url)
                self.assertEqual(res_dash.status_code, 200)
                self.assertContains(res_dash, f'<html lang="{lang_code}" dir="{expected_dir}">')
                self.assertContains(res_dash, nav_dash)
                self.assertContains(res_dash, nav_weather)

                res_weather = self.client.get(weather_url)
                self.assertEqual(res_weather.status_code, 200)
                self.assertContains(res_weather, f'<html lang="{lang_code}" dir="{expected_dir}">')
                self.assertContains(res_weather, nav_weather)

                res_iot = self.client.get(iot_url)
                self.assertEqual(res_iot.status_code, 200)
                self.assertContains(res_iot, f'<html lang="{lang_code}" dir="{expected_dir}">')

                res_copilot = self.client.get(copilot_url)
                self.assertEqual(res_copilot.status_code, 200)
                self.assertContains(res_copilot, f'<html lang="{lang_code}" dir="{expected_dir}">')

    def test_locale_aware_numeral_filter_across_scripts(self):
        from django.utils import translation
        from website.templatetags.website_tags import fa_number

        with translation.override("fa"):
            self.assertEqual(fa_number(12345678), "۱۲٬۳۴۵٬۶۷۸")
        with translation.override("ar"):
            self.assertEqual(fa_number(12345678), "١٢٬٣٤٥٬٦٧٨")
        with translation.override("de"):
            self.assertEqual(fa_number(Decimal("12345.50")), "12.345,5")
        with translation.override("nl"):
            self.assertEqual(fa_number(Decimal("12345.50")), "12.345,5")
        for code in ("en", "fr", "zh-hans", "ja", "ko"):
            with translation.override(code):
                self.assertEqual(fa_number(12345678), "12,345,678")

    def test_weather_service_localizes_advisories_without_cache_leakage(self):
        from django.utils import translation

        advisories = {}
        for code in ("fa", "en", "ar", "de", "ja", "ko", "zh-hans"):
            with translation.override(code):
                ctx = fetch_farm_weather(self.farm)
                advisories[code] = ctx["spraying_advisory"]
                self.assertTrue(ctx["spraying_advisory"])

        # Each language must receive its own distinct localized advisory
        self.assertEqual(len(set(advisories.values())), len(advisories))

