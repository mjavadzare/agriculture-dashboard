"""Template context processor exposing active farm, RBAC permissions, and unread alert count."""

from website.models import OrchardAlert


def active_farm_context(request):
    farm = getattr(request, "active_farm", None)
    membership = getattr(request, "farm_membership", None)
    memberships = getattr(request, "farm_memberships", [])
    unread_alerts_count = 0
    if farm is not None:
        unread_alerts_count = OrchardAlert.objects.filter(farm=farm, is_read=False).count()

    return {
        "active_farm": farm,
        "farm_membership": membership,
        "farm_memberships": memberships,
        "unread_alerts_count": unread_alerts_count,
    }
