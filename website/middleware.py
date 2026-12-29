"""Middleware attaching the verified active Farm tenant to every authenticated request."""

from website.services import resolve_active_farm


class ActiveFarmMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if getattr(request, "user", None) and request.user.is_authenticated:
            farm, membership, memberships = resolve_active_farm(request)
            request.active_farm = farm
            request.farm_membership = membership
            request.farm_memberships = memberships
        else:
            request.active_farm = None
            request.farm_membership = None
            request.farm_memberships = []
        return self.get_response(request)
