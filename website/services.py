"""Domain, financial, analytics, and agro-climate service layer (tenant-isolated & i18n)."""

from datetime import timedelta
from decimal import Decimal
import secrets

from decouple import config
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, F, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import get_language, gettext as _
import requests

from website.models import (
    ActivityLog,
    Card,
    Farm,
    FarmMembership,
    FinancialTransaction,
    OrchardAlert,
    Parcel,
    Product,
    ProductStatus,
    Project,
    Tools,
    ToolsStatus,
    Worker,
)

ACTIVE_FARM_SESSION_KEY = "active_farm_id"

OPENWEATHER_LANG_MAP = {
    "fa": "fa",
    "en": "en",
    "ar": "ar",
    "de": "de",
    "fr": "fr",
    "nl": "nl",
    "zh-hans": "zh_cn",
    "ja": "ja",
    "ko": "kr",
}


def _localized_month_label(month_num: int) -> str:
    months = {
        1: _("Jan"),
        2: _("Feb"),
        3: _("Mar"),
        4: _("Apr"),
        5: _("May"),
        6: _("Jun"),
        7: _("Jul"),
        8: _("Aug"),
        9: _("Sep"),
        10: _("Oct"),
        11: _("Nov"),
        12: _("Dec"),
    }
    return str(months.get(month_num, str(month_num)))


def _localized_weekday_label(weekday_idx: int) -> str:
    days = [
        _("Mon"),
        _("Tue"),
        _("Wed"),
        _("Thu"),
        _("Fri"),
        _("Sat"),
        _("Sun"),
    ]
    return str(days[weekday_idx % 7])


def ensure_default_lookups():
    """Ensure baseline product and equipment statuses exist for new deployments."""
    for name in ("در حال رشد", "گلدهی", "آماده برداشت", "برداشت‌شده"):
        ProductStatus.objects.get_or_create(name=name)
    for name in ("سالم و آماده", "نیازمند سرویس", "در حال تعمیر", "از رده خارج"):
        ToolsStatus.objects.get_or_create(name=name)


def generate_unique_farm_slug(name: str) -> str:
    base = slugify(name, allow_unicode=True) or "orchard"
    candidate = f"{base}-{secrets.token_hex(3)}"
    while Farm.objects.filter(slug=candidate).exists():
        candidate = f"{base}-{secrets.token_hex(4)}"
    return candidate


def ensure_user_has_farm(user, preferred_name: str | None = None) -> Farm:
    """Return user's first active Farm or auto-provision a fresh isolated workspace."""
    existing = (
        FarmMembership.objects.select_related("farm")
        .filter(user=user, is_active=True)
        .order_by("joined_at")
        .first()
    )
    if existing:
        return existing.farm

    ensure_default_lookups()
    display = user.get_full_name().strip() or user.username
    farm_name = preferred_name or _("%(name)s Orchard") % {"name": display}
    with transaction.atomic():
        farm = Farm.objects.create(
            name=farm_name,
            slug=generate_unique_farm_slug(farm_name),
        )
        FarmMembership.objects.create(
            farm=farm,
            user=user,
            role=FarmMembership.Role.OWNER,
            is_active=True,
        )
        OrchardAlert.objects.create(
            farm=farm,
            title=_("Welcome to Classic Orchard"),
            message=_("Register your land parcels, team, crops, and financial ledger so analytics and climate advisories stay live."),
            severity=OrchardAlert.Severity.INFO,
            category=str(_("Onboarding")),
        )
        ActivityLog.objects.create(
            farm=farm,
            actor=user,
            category="farm",
            summary=_("Workspace '%(farm)s' was created.") % {"farm": farm.name},
        )
    return farm


def resolve_active_farm(request):
    """Resolve (farm, membership, all_memberships) strictly for authenticated user."""
    user = request.user
    if not user or not user.is_authenticated:
        return None, None, []

    memberships = list(
        FarmMembership.objects.select_related("farm")
        .filter(user=user, is_active=True)
        .order_by("joined_at")
    )
    if not memberships:
        ensure_user_has_farm(user)
        memberships = list(
            FarmMembership.objects.select_related("farm")
            .filter(user=user, is_active=True)
            .order_by("joined_at")
        )

    session_farm_id = request.session.get(ACTIVE_FARM_SESSION_KEY)
    active_membership = next(
        (m for m in memberships if m.farm_id == session_farm_id),
        memberships[0],
    )
    if request.session.get(ACTIVE_FARM_SESSION_KEY) != active_membership.farm_id:
        request.session[ACTIVE_FARM_SESSION_KEY] = active_membership.farm_id

    return active_membership.farm, active_membership, memberships


def record_activity(farm: Farm, actor, category: str, summary: str):
    return ActivityLog.objects.create(
        farm=farm,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        category=category,
        summary=str(summary)[:240],
    )


@transaction.atomic
def create_financial_transaction(
    *,
    farm: Farm,
    actor,
    tx_type: str,
    category: str,
    title: str,
    amount: Decimal,
    card: Card | None = None,
    project: Project | None = None,
    product: Product | None = None,
    occurred_at=None,
    notes: str = "",
) -> FinancialTransaction:
    """Atomically record a transaction and adjust linked Card balance safely."""
    if card is not None and card.farm_id != farm.id:
        raise ValueError("Selected card does not belong to active farm.")
    if project is not None and project.farm_id != farm.id:
        raise ValueError("Selected project does not belong to active farm.")
    if product is not None and product.farm_id != farm.id:
        raise ValueError("Selected product does not belong to active farm.")

    tx = FinancialTransaction.objects.create(
        farm=farm,
        card=card,
        project=project,
        product=product,
        tx_type=tx_type,
        category=category,
        title=title,
        amount=amount,
        occurred_at=occurred_at or timezone.now(),
        notes=notes,
        created_by=actor if getattr(actor, "is_authenticated", False) else None,
    )

    if card is not None:
        delta = amount if tx_type == FinancialTransaction.TxType.INCOME else -amount
        Card.objects.filter(pk=card.pk, farm=farm).update(budget=F("budget") + delta)

    verb = _("Income") if tx_type == FinancialTransaction.TxType.INCOME else _("Expense")
    record_activity(
        farm=farm,
        actor=actor,
        category="finance",
        summary=_("Recorded %(kind)s '%(title)s' (%(amount)s %(currency)s)")
        % {
            "kind": verb,
            "title": title,
            "amount": f"{amount:,.0f}",
            "currency": farm.currency_label,
        },
    )
    return tx


def _percent_delta(current: Decimal, previous: Decimal) -> int | None:
    if previous <= 0:
        return None
    return int(round(((current - previous) / previous) * Decimal("100")))


def compute_dashboard_analytics(farm: Farm) -> dict:
    """Compute 100% real database-backed KPIs and localized Chart.js series."""
    now = timezone.now()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    prev_month_end = month_start - timedelta(seconds=1)
    prev_month_start = prev_month_end.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    year_start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    prev_year_start = year_start.replace(year=year_start.year - 1)

    tx_qs = FinancialTransaction.objects.filter(farm=farm)

    monthly_expense = tx_qs.filter(
        tx_type=FinancialTransaction.TxType.EXPENSE,
        occurred_at__gte=month_start,
    ).aggregate(total=Coalesce(Sum("amount"), Decimal("0")))["total"]

    prev_monthly_expense = tx_qs.filter(
        tx_type=FinancialTransaction.TxType.EXPENSE,
        occurred_at__gte=prev_month_start,
        occurred_at__lte=prev_month_end,
    ).aggregate(total=Coalesce(Sum("amount"), Decimal("0")))["total"]

    annual_income = tx_qs.filter(
        tx_type=FinancialTransaction.TxType.INCOME,
        occurred_at__gte=year_start,
    ).aggregate(total=Coalesce(Sum("amount"), Decimal("0")))["total"]

    prev_annual_income = tx_qs.filter(
        tx_type=FinancialTransaction.TxType.INCOME,
        occurred_at__gte=prev_year_start,
        occurred_at__lt=year_start,
    ).aggregate(total=Coalesce(Sum("amount"), Decimal("0")))["total"]

    total_income = tx_qs.filter(tx_type=FinancialTransaction.TxType.INCOME).aggregate(
        total=Coalesce(Sum("amount"), Decimal("0"))
    )["total"]
    total_expense = tx_qs.filter(tx_type=FinancialTransaction.TxType.EXPENSE).aggregate(
        total=Coalesce(Sum("amount"), Decimal("0"))
    )["total"]

    workers_qs = Worker.objects.filter(farm=farm)
    projects_qs = Project.objects.filter(farm=farm)
    products_qs = Product.objects.filter(farm=farm)
    parcels_qs = Parcel.objects.filter(farm=farm)

    total_parcel_area = parcels_qs.aggregate(total=Coalesce(Sum("area_hectares"), Decimal("0")))["total"]

    day_labels = []
    day_hours = []
    for offset in range(6, -1, -1):
        day = (now - timedelta(days=offset)).date()
        day_labels.append(_localized_weekday_label(day.weekday()))
        hrs = projects_qs.filter(updated_date__date=day).aggregate(
            total=Coalesce(Sum("work_hours"), Decimal("0"))
        )["total"]
        day_hours.append(float(hrs))

    month_labels = []
    month_income_series = []
    month_expense_series = []
    month_ops_series = []

    cursor_year = now.year
    cursor_month = now.month
    months_window = []
    for _i in range(6):
        months_window.append((cursor_year, cursor_month))
        cursor_month -= 1
        if cursor_month == 0:
            cursor_month = 12
            cursor_year -= 1
    months_window.reverse()

    divisor = Decimal("1000000") if farm.currency in {Farm.Currency.IRT, Farm.Currency.IRR} else Decimal("1")
    for yr, mo in months_window:
        month_labels.append(_localized_month_label(mo))
        inc = tx_qs.filter(
            tx_type=FinancialTransaction.TxType.INCOME,
            occurred_at__year=yr,
            occurred_at__month=mo,
        ).aggregate(total=Coalesce(Sum("amount"), Decimal("0")))["total"]
        exp = tx_qs.filter(
            tx_type=FinancialTransaction.TxType.EXPENSE,
            occurred_at__year=yr,
            occurred_at__month=mo,
        ).aggregate(total=Coalesce(Sum("amount"), Decimal("0")))["total"]
        ops = projects_qs.filter(created_date__year=yr, created_date__month=mo).aggregate(c=Count("id"))["c"]

        month_income_series.append(round(float(inc / divisor), 2))
        month_expense_series.append(round(float(exp / divisor), 2))
        month_ops_series.append(int(ops))

    currency_unit = (
        str(_("Million %(currency)s") % {"currency": farm.currency_label})
        if farm.currency in {Farm.Currency.IRT, Farm.Currency.IRR}
        else farm.currency_label
    )

    return {
        "monthly_expense": monthly_expense,
        "monthly_expense_delta": _percent_delta(monthly_expense, prev_monthly_expense),
        "annual_income": annual_income,
        "annual_income_delta": _percent_delta(annual_income, prev_annual_income),
        "net_balance": total_income - total_expense,
        "available_workers_count": workers_qs.filter(status=True).count(),
        "total_workers_count": workers_qs.count(),
        "done_projects_count": projects_qs.filter(completion=100).count(),
        "total_projects_count": projects_qs.count(),
        "total_products_count": products_qs.count(),
        "total_parcels_count": parcels_qs.count(),
        "total_parcel_area": total_parcel_area or farm.area_hectares,
        "chart_data": {
            "currency_unit": currency_unit,
            "label_hours": str(_("Work Hours")),
            "label_income": str(_("Income")),
            "label_expense": str(_("Expense")),
            "label_ops": str(_("Operations Count")),
            "weekly_labels": day_labels,
            "weekly_hours": day_hours,
            "monthly_labels": month_labels,
            "monthly_income": month_income_series,
            "monthly_expense": month_expense_series,
            "monthly_ops": month_ops_series,
        },
    }


def _build_agro_advisories(weather_data: dict) -> dict:
    """Derive localized spraying wind check, frost status, and daily GDD estimate."""
    main = weather_data.get("main", {})
    wind_ms = float(weather_data.get("wind", {}).get("speed", 2.6))
    wind_kmh = round(wind_ms * 3.6, 1)
    temp_min = float(main.get("temp_min", 6.0))
    temp_max = float(main.get("temp_max", 18.0))
    weather_list = weather_data.get("weather") or [{}]
    description = weather_list[0].get("description") or str(_("Clear to partly cloudy"))

    daily_gdd = round(max(0.0, ((temp_max + temp_min) / 2.0) - 10.0), 1)

    if temp_min <= 0:
        frost_status = str(_("Frost Warning"))
    elif temp_min <= 3:
        frost_status = str(_("Overnight Watch"))
    else:
        frost_status = str(_("Safe"))

    from website.templatetags.website_tags import fa_number

    wind_display = fa_number(wind_kmh)
    if wind_kmh > 15:
        spraying_advisory = str(
            _("Wind speed (%(wind)s km/h) exceeds safe spraying threshold; postpone spraying to calm early morning hours.")
            % {"wind": wind_display}
        )
    elif temp_min <= 2:
        spraying_advisory = str(
            _("Overnight temperatures may dip near freezing; protect young saplings and check irrigation lines.")
        )
    else:
        spraying_advisory = str(
            _("Wind speed (%(wind)s km/h) and current atmospheric conditions are favorable for spraying, pruning, and irrigation.")
            % {"wind": wind_display}
        )

    return {
        "wind_kmh": wind_kmh,
        "frost_status": frost_status,
        "spraying_advisory": spraying_advisory,
        "weather_description": description,
        "daily_gdd": daily_gdd,
    }


def fetch_farm_weather(farm: Farm) -> dict:
    """Fetch and spatially cache weather per (lat, lon, language) with graceful fallback."""
    active_lang = (get_language() or "fa").lower()
    owm_lang = OPENWEATHER_LANG_MAP.get(active_lang, "en")
    lat = round(float(farm.latitude), 2)
    lon = round(float(farm.longitude), 2)
    cache_key = f"orchard_weather_cell_{lat}_{lon}_{owm_lang}_v3"
    cached = cache.get(cache_key)
    weather_is_fallback = False

    if cached is not None:
        data = cached
    else:
        api_key = config("openweather_apikey", default="")
        data = None
        if api_key:
            try:
                response = requests.get(
                    "https://api.openweathermap.org/data/2.5/weather",
                    params={
                        "lat": float(farm.latitude),
                        "lon": float(farm.longitude),
                        "appid": api_key,
                        "units": "metric",
                        "lang": owm_lang,
                    },
                    timeout=5,
                )
                response.raise_for_status()
                payload = response.json()
                if "main" in payload:
                    payload["main"]["temp"] = round(payload["main"]["temp"], 1)
                    payload["main"]["feels_like"] = round(payload["main"]["feels_like"], 1)
                    payload["main"]["temp_min"] = round(payload["main"]["temp_min"], 1)
                    payload["main"]["temp_max"] = round(payload["main"]["temp_max"], 1)
                    data = payload
                    cache.set(cache_key, data, 900)
            except (requests.RequestException, ValueError, KeyError):
                data = None

        if data is None:
            weather_is_fallback = True
            data = {
                "name": farm.region or farm.name,
                "main": {
                    "temp": 14.5,
                    "feels_like": 13.8,
                    "temp_min": 6.2,
                    "temp_max": 18.4,
                    "humidity": 46,
                    "pressure": 1016,
                },
                "wind": {"speed": 2.6},
                "weather": [{"description": str(_("Clear to partly cloudy"))}],
            }

    return {
        "weather": data,
        "weather_is_fallback": weather_is_fallback,
        **_build_agro_advisories(data),
    }
