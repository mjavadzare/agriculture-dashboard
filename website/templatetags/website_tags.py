from decimal import Decimal, InvalidOperation

from django import template
from django.template.defaultfilters import stringfilter
from django.utils.translation import get_language

from website.models import Worker

register = template.Library()

_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_ARABIC_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


@register.filter
@stringfilter
def upto(value, delimiter=None):
    return value.split(delimiter)[0]
upto.is_safe = True


@register.filter
def fa_number(value):
    """Locale-aware number formatter: Persian numerals in fa, Arabic-Indic in ar, standard international grouping otherwise."""
    lang = (get_language() or "fa").lower()
    if value is None or value == "":
        zero = "0"
        if lang.startswith("fa"):
            return "۰"
        if lang.startswith("ar"):
            return "٠"
        return zero
    try:
        dec = Decimal(str(value))
        if dec == dec.to_integral_value():
            formatted = f"{int(dec):,}"
        else:
            formatted = f"{dec:,.2f}".rstrip("0").rstrip(".")

        if lang.startswith("fa"):
            return formatted.replace(",", "٬").translate(_PERSIAN_DIGITS)
        if lang.startswith("ar"):
            return formatted.replace(",", "٬").translate(_ARABIC_DIGITS)
        if lang.startswith(("de", "nl")):
            # European dot thousand separator, comma decimal separator
            return formatted.replace(",", "_").replace(".", ",").replace("_", ".")
        return formatted
    except (InvalidOperation, ValueError):
        text = str(value)
        if lang.startswith("fa"):
            return text.translate(_PERSIAN_DIGITS)
        if lang.startswith("ar"):
            return text.translate(_ARABIC_DIGITS)
        return text


@register.simple_tag(takes_context=True)
def available_workers(context):
    farm = context.get("active_farm")
    if farm is None:
        return 0
    return Worker.objects.filter(farm=farm, status=True).count()


@register.simple_tag
def card_number_sep(number):
    text = str(number or "").strip()
    if "•" in text:
        return text
    cleaned = "".join(text.split()).replace("-", "")
    return " ".join(cleaned[i : i + 4] for i in range(0, len(cleaned), 4))