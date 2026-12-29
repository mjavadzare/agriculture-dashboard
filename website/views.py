import csv
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from account.models import APIToken
from website.forms import (
    APITokenCreateForm,
    CardForm,
    FarmCreateForm,
    FarmForm,
    FarmMemberInviteForm,
    FinancialTransactionForm,
    OrchardAlertForm,
    ParcelForm,
    ProductForm,
    ProjectForm,
    ToolsForm,
    WorkerForm,
)
from website.models import (
    ActivityLog,
    Card,
    FarmMembership,
    FinancialTransaction,
    OrchardAlert,
    Parcel,
    Product,
    Project,
    Tools,
    Worker,
)
from website.services import (
    ACTIVE_FARM_SESSION_KEY,
    compute_dashboard_analytics,
    create_financial_transaction,
    ensure_default_lookups,
    fetch_farm_weather,
    generate_unique_farm_slug,
    record_activity,
)


def _check_permission(request, attr: str) -> bool:
    membership = getattr(request, "farm_membership", None)
    return bool(membership and getattr(membership, attr, False))


def _forbid_if_no_permission(request, attr: str, message: str):
    if not _check_permission(request, attr):
        messages.error(request, message)
        return HttpResponseForbidden(message)
    return None


@login_required
def dashboard_view(request, *args, **kwargs):
    farm = request.active_farm
    ensure_default_lookups()
    analytics = compute_dashboard_analytics(farm)
    projects = (
        Project.objects.filter(farm=farm)
        .select_related("parcel")
        .prefetch_related("members")
        .all()
    )
    activities = ActivityLog.objects.filter(farm=farm).select_related("actor")[:8]
    project_form = ProjectForm(farm=farm)

    context = {
        "projects": projects,
        "activities": activities,
        "project_form": project_form,
        "done_projects": analytics["done_projects_count"],
        "total_projects": analytics["total_projects_count"],
        "total_workers": analytics["total_workers_count"],
        "total_products": analytics["total_products_count"],
        "analytics": analytics,
        "chart_data": analytics["chart_data"],
    }
    return render(request, "dashboard.html", context)


@login_required
def tables_view(request, *args, **kwargs):
    farm = request.active_farm
    ensure_default_lookups()
    parcels = Parcel.objects.filter(farm=farm)
    workers = Worker.objects.filter(farm=farm)
    products = Product.objects.filter(farm=farm).select_related("status", "parcel")
    tools = Tools.objects.filter(farm=farm).select_related("status")

    context = {
        "parcels": parcels,
        "workers": workers,
        "products": products,
        "tools": tools,
        "parcel_form": ParcelForm(),
        "worker_form": WorkerForm(),
        "product_form": ProductForm(farm=farm),
        "tools_form": ToolsForm(),
    }
    return render(request, "tables.html", context)


@login_required
def billing_view(request, *args, **kwargs):
    farm = request.active_farm
    cards = Card.objects.filter(farm=farm)
    transactions_qs = (
        FinancialTransaction.objects.filter(farm=farm)
        .select_related("card", "project", "product")[:25]
    )

    now = timezone.now()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    tx_month = FinancialTransaction.objects.filter(farm=farm, occurred_at__gte=month_start)
    monthly_income = tx_month.filter(tx_type=FinancialTransaction.TxType.INCOME).aggregate(
        total=Coalesce(Sum("amount"), Decimal("0"))
    )["total"]
    monthly_expense = tx_month.filter(tx_type=FinancialTransaction.TxType.EXPENSE).aggregate(
        total=Coalesce(Sum("amount"), Decimal("0"))
    )["total"]
    total_cards_balance = cards.aggregate(total=Coalesce(Sum("budget"), Decimal("0")))["total"]

    context = {
        "cards": cards,
        "primary_card": cards.first(),
        "transactions": transactions_qs,
        "monthly_income": monthly_income,
        "monthly_expense": monthly_expense,
        "total_cards_balance": total_cards_balance,
        "card_form": CardForm(),
        "tx_form": FinancialTransactionForm(farm=farm),
    }
    return render(request, "billing.html", context)


@login_required
def weather_view(request, *args, **kwargs):
    farm = request.active_farm
    weather_ctx = fetch_farm_weather(farm)
    return render(request, "weather.html", weather_ctx)


@login_required
def notifications_view(request, *args, **kwargs):
    farm = request.active_farm
    alerts = OrchardAlert.objects.filter(farm=farm)
    context = {
        "alerts": alerts,
        "alert_form": OrchardAlertForm(),
    }
    return render(request, "notifications.html", context)


@login_required
@require_POST
def parcel_create_view(request):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to manage land parcels.")):
        return resp
    farm = request.active_farm
    form = ParcelForm(request.POST)
    if form.is_valid():
        parcel = form.save(commit=False)
        parcel.farm = farm
        parcel.save()
        record_activity(farm, request.user, "farm", _("Parcel '%(name)s' was registered.") % {"name": parcel.name})
        messages.success(request, _("Parcel '%(name)s' saved successfully.") % {"name": parcel.name})
    else:
        messages.error(request, _("Please check the land parcel details and try again."))
    return redirect("website:tables")


@login_required
def parcel_edit_view(request, pk):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to edit land parcels.")):
        return resp
    farm = request.active_farm
    parcel = get_object_or_404(Parcel, pk=pk, farm=farm)
    form = ParcelForm(request.POST or None, instance=parcel)
    if request.method == "POST" and form.is_valid():
        form.save()
        record_activity(farm, request.user, "farm", _("Parcel '%(name)s' was updated.") % {"name": parcel.name})
        messages.success(request, _("Parcel updated successfully."))
        return redirect("website:tables")
    return render(
        request,
        "entity_form.html",
        {"form": form, "entity_title": _("Edit Parcel: %(name)s") % {"name": parcel.name}, "back_url": "website:tables"},
    )


@login_required
@require_POST
def parcel_delete_view(request, pk):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to delete land parcels.")):
        return resp
    farm = request.active_farm
    parcel = get_object_or_404(Parcel, pk=pk, farm=farm)
    name = parcel.name
    parcel.delete()
    record_activity(farm, request.user, "farm", _("Parcel '%(name)s' was deleted.") % {"name": name})
    messages.info(request, _("Parcel '%(name)s' deleted.") % {"name": name})
    return redirect("website:tables")


@login_required
@require_POST
def worker_create_view(request):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to manage workers.")):
        return resp
    farm = request.active_farm
    form = WorkerForm(request.POST)
    if form.is_valid():
        worker = form.save(commit=False)
        worker.farm = farm
        worker.save()
        record_activity(farm, request.user, "worker", _("Worker '%(name)s' was added.") % {"name": worker.name})
        messages.success(request, _("Worker '%(name)s' saved successfully.") % {"name": worker.name})
    else:
        messages.error(request, _("Please check the worker details and try again."))
    return redirect("website:tables")


@login_required
def worker_edit_view(request, pk):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to edit workers.")):
        return resp
    farm = request.active_farm
    worker = get_object_or_404(Worker, pk=pk, farm=farm)
    form = WorkerForm(request.POST or None, instance=worker)
    if request.method == "POST" and form.is_valid():
        form.save()
        record_activity(farm, request.user, "worker", _("Worker '%(name)s' was updated.") % {"name": worker.name})
        messages.success(request, _("Worker updated successfully."))
        return redirect("website:tables")
    return render(
        request,
        "entity_form.html",
        {"form": form, "entity_title": _("Edit Worker: %(name)s") % {"name": worker.name}, "back_url": "website:tables"},
    )


@login_required
@require_POST
def worker_delete_view(request, pk):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to delete workers.")):
        return resp
    farm = request.active_farm
    worker = get_object_or_404(Worker, pk=pk, farm=farm)
    name = worker.name
    worker.delete()
    record_activity(farm, request.user, "worker", _("Worker '%(name)s' was removed.") % {"name": name})
    messages.info(request, _("Worker '%(name)s' deleted.") % {"name": name})
    return redirect("website:tables")


@login_required
@require_POST
def project_create_view(request):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to create operations.")):
        return resp
    farm = request.active_farm
    form = ProjectForm(request.POST, farm=farm)
    if form.is_valid():
        project = form.save(commit=False)
        project.farm = farm
        project.save()
        form.save_m2m()
        record_activity(
            farm,
            request.user,
            "project",
            _("Operation '%(name)s' created (%(pct)s%%).") % {"name": project.name, "pct": project.completion},
        )
        messages.success(request, _("Operation '%(name)s' created successfully.") % {"name": project.name})
    else:
        messages.error(request, _("Please review the operation details and try again."))
    return redirect("website:dashboard")


@login_required
def project_edit_view(request, pk):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to edit operations.")):
        return resp
    farm = request.active_farm
    project = get_object_or_404(Project, pk=pk, farm=farm)
    form = ProjectForm(request.POST or None, instance=project, farm=farm)
    if request.method == "POST" and form.is_valid():
        form.save()
        record_activity(farm, request.user, "project", _("Operation '%(name)s' updated.") % {"name": project.name})
        messages.success(request, _("Operation updated successfully."))
        return redirect("website:dashboard")
    return render(
        request,
        "entity_form.html",
        {"form": form, "entity_title": _("Edit Operation: %(name)s") % {"name": project.name}, "back_url": "website:dashboard"},
    )


@login_required
@require_POST
def project_delete_view(request, pk):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to delete operations.")):
        return resp
    farm = request.active_farm
    project = get_object_or_404(Project, pk=pk, farm=farm)
    name = project.name
    project.delete()
    record_activity(farm, request.user, "project", _("Operation '%(name)s' deleted.") % {"name": name})
    messages.info(request, _("Operation '%(name)s' deleted.") % {"name": name})
    return redirect("website:dashboard")


@login_required
@require_POST
def product_create_view(request):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to manage products.")):
        return resp
    farm = request.active_farm
    form = ProductForm(request.POST, farm=farm)
    if form.is_valid():
        product = form.save(commit=False)
        product.farm = farm
        product.save()
        record_activity(farm, request.user, "inventory", _("Product '%(name)s' registered.") % {"name": product.name})
        messages.success(request, _("Product '%(name)s' saved successfully.") % {"name": product.name})
    else:
        messages.error(request, _("Please check the product details and try again."))
    return redirect("website:tables")


@login_required
def product_edit_view(request, pk):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to edit products.")):
        return resp
    farm = request.active_farm
    product = get_object_or_404(Product, pk=pk, farm=farm)
    form = ProductForm(request.POST or None, instance=product, farm=farm)
    if request.method == "POST" and form.is_valid():
        form.save()
        record_activity(farm, request.user, "inventory", _("Product '%(name)s' updated.") % {"name": product.name})
        messages.success(request, _("Product updated successfully."))
        return redirect("website:tables")
    return render(
        request,
        "entity_form.html",
        {"form": form, "entity_title": _("Edit Product: %(name)s") % {"name": product.name}, "back_url": "website:tables"},
    )


@login_required
@require_POST
def product_delete_view(request, pk):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to delete products.")):
        return resp
    farm = request.active_farm
    product = get_object_or_404(Product, pk=pk, farm=farm)
    name = product.name
    product.delete()
    record_activity(farm, request.user, "inventory", _("Product '%(name)s' deleted.") % {"name": name})
    messages.info(request, _("Product '%(name)s' deleted.") % {"name": name})
    return redirect("website:tables")


@login_required
@require_POST
def tool_create_view(request):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to manage equipment.")):
        return resp
    farm = request.active_farm
    form = ToolsForm(request.POST)
    if form.is_valid():
        tool = form.save(commit=False)
        tool.farm = farm
        tool.save()
        record_activity(farm, request.user, "inventory", _("Equipment '%(name)s' added.") % {"name": tool.name})
        messages.success(request, _("Equipment '%(name)s' saved successfully.") % {"name": tool.name})
    else:
        messages.error(request, _("Please check the equipment details and try again."))
    return redirect("website:tables")


@login_required
def tool_edit_view(request, pk):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to edit equipment.")):
        return resp
    farm = request.active_farm
    tool = get_object_or_404(Tools, pk=pk, farm=farm)
    form = ToolsForm(request.POST or None, instance=tool)
    if request.method == "POST" and form.is_valid():
        form.save()
        record_activity(farm, request.user, "inventory", _("Equipment '%(name)s' updated.") % {"name": tool.name})
        messages.success(request, _("Equipment updated successfully."))
        return redirect("website:tables")
    return render(
        request,
        "entity_form.html",
        {"form": form, "entity_title": _("Edit Equipment: %(name)s") % {"name": tool.name}, "back_url": "website:tables"},
    )


@login_required
@require_POST
def tool_delete_view(request, pk):
    if resp := _forbid_if_no_permission(request, "can_manage_operations", _("You do not have permission to delete equipment.")):
        return resp
    farm = request.active_farm
    tool = get_object_or_404(Tools, pk=pk, farm=farm)
    name = tool.name
    tool.delete()
    record_activity(farm, request.user, "inventory", _("Equipment '%(name)s' removed.") % {"name": name})
    messages.info(request, _("Equipment '%(name)s' deleted.") % {"name": name})
    return redirect("website:tables")


@login_required
@require_POST
def card_create_view(request):
    if resp := _forbid_if_no_permission(request, "can_manage_finance", _("You do not have permission to manage bank cards.")):
        return resp
    farm = request.active_farm
    form = CardForm(request.POST)
    if form.is_valid():
        with transaction.atomic():
            card = form.save(commit=False)
            card.farm = farm
            if card.is_primary:
                Card.objects.filter(farm=farm, is_primary=True).update(is_primary=False)
            card.save()
        record_activity(farm, request.user, "finance", _("Bank account '%(name)s' registered.") % {"name": card.name})
        messages.success(request, _("Bank card '%(name)s' saved securely (masked).") % {"name": card.name})
    else:
        messages.error(request, _("Please check the bank card details and try again."))
    return redirect("website:billing")


@login_required
def card_edit_view(request, pk):
    if resp := _forbid_if_no_permission(request, "can_manage_finance", _("You do not have permission to edit bank cards.")):
        return resp
    farm = request.active_farm
    card = get_object_or_404(Card, pk=pk, farm=farm)
    form = CardForm(request.POST or None, instance=card)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            updated = form.save(commit=False)
            if updated.is_primary:
                Card.objects.filter(farm=farm, is_primary=True).exclude(pk=card.pk).update(is_primary=False)
            updated.save()
        record_activity(farm, request.user, "finance", _("Bank account '%(name)s' updated.") % {"name": card.name})
        messages.success(request, _("Bank card updated successfully."))
        return redirect("website:billing")
    return render(
        request,
        "entity_form.html",
        {"form": form, "entity_title": _("Edit Card: %(name)s") % {"name": card.name}, "back_url": "website:billing"},
    )


@login_required
@require_POST
def card_delete_view(request, pk):
    if resp := _forbid_if_no_permission(request, "can_manage_finance", _("You do not have permission to delete bank cards.")):
        return resp
    farm = request.active_farm
    card = get_object_or_404(Card, pk=pk, farm=farm)
    name = card.name
    card.delete()
    record_activity(farm, request.user, "finance", _("Bank account '%(name)s' deleted.") % {"name": name})
    messages.info(request, _("Bank card '%(name)s' deleted.") % {"name": name})
    return redirect("website:billing")


@login_required
@require_POST
def transaction_create_view(request):
    if resp := _forbid_if_no_permission(request, "can_manage_finance", _("You do not have permission to record financial transactions.")):
        return resp
    farm = request.active_farm
    form = FinancialTransactionForm(request.POST, farm=farm)
    if form.is_valid():
        cd = form.cleaned_data
        create_financial_transaction(
            farm=farm,
            actor=request.user,
            tx_type=cd["tx_type"],
            category=cd["category"],
            title=cd["title"],
            amount=cd["amount"],
            card=cd.get("card"),
            project=cd.get("project"),
            product=cd.get("product"),
            notes=cd.get("notes", ""),
        )
        messages.success(request, _("Transaction '%(title)s' recorded in ledger.") % {"title": cd["title"]})
    else:
        messages.error(request, _("Please check the transaction details and try again."))
    return redirect("website:billing")


@login_required
@require_POST
def alert_create_view(request):
    farm = request.active_farm
    form = OrchardAlertForm(request.POST)
    if form.is_valid():
        alert = form.save(commit=False)
        alert.farm = farm
        alert.save()
        record_activity(farm, request.user, "alert", _("Reminder '%(title)s' added.") % {"title": alert.title})
        messages.success(request, _("New reminder saved successfully."))
    else:
        messages.error(request, _("Please fill in the reminder title and message."))
    return redirect("website:notifications")


@login_required
@require_POST
def alert_mark_read_view(request, pk):
    farm = request.active_farm
    alert = get_object_or_404(OrchardAlert, pk=pk, farm=farm)
    alert.is_read = True
    alert.save(update_fields=["is_read"])
    return redirect("website:notifications")


@login_required
@require_POST
def alert_mark_all_read_view(request):
    farm = request.active_farm
    OrchardAlert.objects.filter(farm=farm, is_read=False).update(is_read=True)
    messages.success(request, _("All alerts marked as read."))
    return redirect("website:notifications")


@login_required
@require_POST
def alert_delete_view(request, pk):
    farm = request.active_farm
    alert = get_object_or_404(OrchardAlert, pk=pk, farm=farm)
    alert.delete()
    return redirect("website:notifications")


@login_required
@require_POST
def farm_switch_view(request):
    farm_id = request.POST.get("farm_id")
    membership = (
        FarmMembership.objects.select_related("farm")
        .filter(user=request.user, farm_id=farm_id, is_active=True)
        .first()
    )
    if membership is None:
        return HttpResponseForbidden(_("You do not have access to that orchard workspace."))

    request.session[ACTIVE_FARM_SESSION_KEY] = membership.farm_id
    messages.info(request, _("Switched active workspace to '%(farm)s'.") % {"farm": membership.farm.name})
    return redirect(request.POST.get("next") or "website:dashboard")


@login_required
@require_POST
def farm_create_view(request):
    form = FarmCreateForm(request.POST)
    if form.is_valid():
        with transaction.atomic():
            farm = form.save(commit=False)
            farm.slug = generate_unique_farm_slug(farm.name)
            farm.save()
            FarmMembership.objects.create(
                farm=farm,
                user=request.user,
                role=FarmMembership.Role.OWNER,
                is_active=True,
            )
            record_activity(farm, request.user, "farm", _("Workspace '%(farm)s' was created.") % {"farm": farm.name})
        request.session[ACTIVE_FARM_SESSION_KEY] = farm.id
        messages.success(request, _("New orchard workspace '%(farm)s' created and activated.") % {"farm": farm.name})
    else:
        messages.error(request, _("Please verify the new orchard workspace details."))
    return redirect("website:farm-settings")


@login_required
def farm_settings_view(request):
    farm = request.active_farm
    farm_form = FarmForm(instance=farm)
    create_farm_form = FarmCreateForm()
    invite_form = FarmMemberInviteForm()
    token_form = APITokenCreateForm()
    new_raw_token = request.session.pop("newly_created_api_token", None)

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "update_farm":
            if resp := _forbid_if_no_permission(request, "can_manage_farm", _("Only owners or managers can update farm settings.")):
                return resp
            farm_form = FarmForm(request.POST, instance=farm)
            if farm_form.is_valid():
                farm_form.save()
                record_activity(farm, request.user, "farm", _("Farm settings for '%(farm)s' were updated.") % {"farm": farm.name})
                messages.success(request, _("Farm settings saved successfully."))
                return redirect("website:farm-settings")

        elif action == "invite_member":
            if resp := _forbid_if_no_permission(request, "can_manage_farm", _("Only owners or managers can manage team members.")):
                return resp
            invite_form = FarmMemberInviteForm(request.POST)
            if invite_form.is_valid():
                target_user = invite_form.resolved_user
                role = invite_form.cleaned_data["role"]
                membership, _created = FarmMembership.objects.update_or_create(
                    farm=farm,
                    user=target_user,
                    defaults={"role": role, "is_active": True},
                )
                record_activity(
                    farm,
                    request.user,
                    "farm",
                    _("Member '%(user)s' assigned role %(role)s.") % {"user": target_user.username, "role": membership.get_role_display()},
                )
                messages.success(request, _("Team membership for '%(user)s' saved.") % {"user": target_user.username})
                return redirect("website:farm-settings")

        elif action == "create_api_token":
            token_form = APITokenCreateForm(request.POST)
            if token_form.is_valid():
                _token_obj, raw_key = APIToken.create_for_user(request.user, name=token_form.cleaned_data["name"])
                request.session["newly_created_api_token"] = raw_key
                messages.success(request, _("New API key generated. Copy it now as it will not be shown again."))
                return redirect("website:farm-settings")

        elif action == "revoke_api_token":
            token_id = request.POST.get("token_id")
            APIToken.objects.filter(pk=token_id, user=request.user).update(is_active=False)
            messages.info(request, _("API key revoked."))
            return redirect("website:farm-settings")

    members = FarmMembership.objects.filter(farm=farm, is_active=True).select_related("user")
    api_tokens = APIToken.objects.filter(user=request.user, is_active=True)

    return render(
        request,
        "farm_settings.html",
        {
            "farm_form": farm_form,
            "create_farm_form": create_farm_form,
            "invite_form": invite_form,
            "token_form": token_form,
            "members": members,
            "api_tokens": api_tokens,
            "new_raw_token": new_raw_token,
        },
    )


@login_required
def export_transactions_csv(request):
    farm = request.active_farm
    response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    response["Content-Disposition"] = f'attachment; filename="ledger-{farm.slug}.csv"'
    writer = csv.writer(response)
    writer.writerow([
        _("ID"),
        _("Date"),
        _("Type"),
        _("Category"),
        _("Description"),
        _("Amount (%(currency)s)") % {"currency": farm.currency_label},
        _("Card"),
        _("Notes"),
    ])
    for tx in FinancialTransaction.objects.filter(farm=farm).select_related("card"):
        writer.writerow([
            tx.id,
            timezone.localtime(tx.occurred_at).strftime("%Y-%m-%d %H:%M"),
            tx.get_tx_type_display(),
            tx.get_category_display(),
            tx.title,
            tx.amount,
            tx.card.name if tx.card else _("Cash"),
            tx.notes,
        ])
    return response


@login_required
def export_tables_csv(request):
    farm = request.active_farm
    response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    response["Content-Disposition"] = f'attachment; filename="registers-{farm.slug}.csv"'
    writer = csv.writer(response)
    writer.writerow([_("Section"), _("Name"), _("Details"), _("Amount / Budget"), _("Status")])
    for p in Parcel.objects.filter(farm=farm):
        writer.writerow([_("Land Parcel"), p.name, p.crop_type, f"{p.area_hectares} ha", p.get_irrigation_type_display()])
    for w in Worker.objects.filter(farm=farm):
        writer.writerow([_("Worker"), w.name, w.skill, f"{w.salary} {farm.currency_label}", _("Available") if w.status else _("Unavailable")])
    for pr in Product.objects.filter(farm=farm).select_related("status"):
        writer.writerow([_("Product"), pr.name, f"{pr.completion}%", f"{pr.budget} {farm.currency_label}", pr.status.name])
    for t in Tools.objects.filter(farm=farm).select_related("status"):
        writer.writerow([_("Equipment"), t.name, str(t.number), "-", t.status.name])
    return response
