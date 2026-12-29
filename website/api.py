"""Commercial OpenAPI 3.1 REST API (v1) built with Django Ninja — mobile & integration ready."""

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from django.shortcuts import get_object_or_404
from ninja import NinjaAPI, Schema, Status
from ninja.errors import HttpError
from ninja.security import HttpBearer, SessionAuth

from account.models import APIToken
from website.models import (
    Card,
    Farm,
    FarmMembership,
    FinancialTransaction,
    Parcel,
    Product,
    ProductStatus,
    Project,
    Tools,
    ToolsStatus,
    Worker,
)
from website.services import (
    compute_dashboard_analytics,
    create_financial_transaction,
    ensure_default_lookups,
    ensure_user_has_farm,
    fetch_farm_weather,
    record_activity,
)


class OrchardBearerAuth(HttpBearer):
    """Authenticate external mobile/IoT clients via hashed Bearer APIToken."""

    def authenticate(self, request, token: str):
        api_token = APIToken.authenticate_raw_key(token)
        if api_token is not None:
            request.user = api_token.user
            return api_token.user
        return None


api = NinjaAPI(
    title="Classic Orchard Commercial API",
    version="1.0.0",
    description=(
        "Official OpenAPI 3.1 REST API for the Classic Orchard multi-tenant agricultural management platform. "
        "Supports hashed Bearer API tokens, session auth, strict X-Farm-ID tenant isolation, and role-based access control (RBAC)."
    ),
    urls_namespace="orchard_api_v1",
)

AUTH_METHODS = [OrchardBearerAuth(), SessionAuth()]


def _resolve_api_tenant(request) -> tuple[Farm, FarmMembership]:
    """Strictly resolve and verify active Farm membership for the authenticated API user."""
    user = request.auth
    if not user or not getattr(user, "is_authenticated", False):
        raise HttpError(401, "Authentication required.")

    header_farm_id = request.headers.get("X-Farm-ID")
    if header_farm_id:
        try:
            farm_id_int = int(header_farm_id)
        except ValueError as exc:
            raise HttpError(400, "Invalid X-Farm-ID header.") from exc
        membership = (
            FarmMembership.objects.select_related("farm")
            .filter(user=user, farm_id=farm_id_int, is_active=True)
            .first()
        )
        if membership is None:
            raise HttpError(403, "You do not have access to the requested farm.")
        return membership.farm, membership

    membership = (
        FarmMembership.objects.select_related("farm")
        .filter(user=user, is_active=True)
        .order_by("joined_at")
        .first()
    )
    if membership is None:
        farm = ensure_user_has_farm(user)
        membership = FarmMembership.objects.get(user=user, farm=farm)
    return membership.farm, membership


def _require_api_permission(membership: FarmMembership, attr: str):
    if not getattr(membership, attr, False):
        raise HttpError(403, "Insufficient role permissions for this operation.")


# =========================================================================
# Pydantic v2 Schemas
# =========================================================================


class FarmOut(Schema):
    id: int
    name: str
    slug: str
    region: str
    area_hectares: Decimal
    latitude: Decimal
    longitude: Decimal
    currency: str
    subscription_plan: str
    role: str


class ParcelIn(Schema):
    name: str
    crop_type: str
    area_hectares: Decimal = Decimal("0.50")
    tree_count: int = 0
    irrigation_type: str = Parcel.IrrigationType.DRIP
    soil_type: str = ""
    notes: str = ""


class ParcelOut(Schema):
    id: int
    name: str
    crop_type: str
    area_hectares: Decimal
    tree_count: int
    irrigation_type: str
    soil_type: str


class WorkerIn(Schema):
    name: str
    skill: str = "کارگر ساده"
    salary: Decimal = Decimal("600000")
    phone: str = ""
    status: bool = True


class WorkerPatch(Schema):
    name: Optional[str] = None
    skill: Optional[str] = None
    salary: Optional[Decimal] = None
    phone: Optional[str] = None
    status: Optional[bool] = None


class WorkerOut(Schema):
    id: int
    name: str
    skill: str
    salary: Decimal
    phone: str
    status: bool
    last_employed: date


class ProjectIn(Schema):
    name: str
    category: str = Project.Category.OTHER
    parcel_id: Optional[int] = None
    budget: Decimal = Decimal("0")
    work_hours: Decimal = Decimal("0")
    completion: int = 0
    due_date: Optional[date] = None
    member_ids: list[int] = []


class ProjectPatch(Schema):
    name: Optional[str] = None
    category: Optional[str] = None
    budget: Optional[Decimal] = None
    work_hours: Optional[Decimal] = None
    completion: Optional[int] = None


class ProjectOut(Schema):
    id: int
    name: str
    category: str
    parcel_id: Optional[int]
    budget: Decimal
    work_hours: Decimal
    completion: int
    due_date: Optional[date]


class ProductIn(Schema):
    name: str
    parcel_id: Optional[int] = None
    status_name: str = "در حال رشد"
    budget: Decimal = Decimal("0")
    expected_yield_kg: Decimal = Decimal("0")
    completion: int = 0


class ProductOut(Schema):
    id: int
    name: str
    parcel_id: Optional[int]
    status: str
    budget: Decimal
    expected_yield_kg: Decimal
    completion: int


class ToolIn(Schema):
    name: str
    number: int = 1
    status_name: str = "سالم و آماده"


class ToolOut(Schema):
    id: int
    name: str
    number: int
    status: str


class TransactionIn(Schema):
    tx_type: str
    category: str = FinancialTransaction.Category.OTHER
    title: str
    amount: Decimal
    card_id: Optional[int] = None
    project_id: Optional[int] = None
    product_id: Optional[int] = None
    notes: str = ""


class TransactionOut(Schema):
    id: int
    tx_type: str
    category: str
    title: str
    amount: Decimal
    card_id: Optional[int]
    occurred_at: datetime
    notes: str


# =========================================================================
# Health & Workspace Endpoints
# =========================================================================


@api.get("/v1/health", tags=["System"])
def health_check(request):
    return {"status": "ok", "service": "classic-orchard-api", "version": "1.0.0"}


@api.get("/v1/farms", response=list[FarmOut], auth=AUTH_METHODS, tags=["Workspaces"])
def list_farms(request):
    memberships = FarmMembership.objects.select_related("farm").filter(user=request.auth, is_active=True)
    return [
        FarmOut(
            id=m.farm.id,
            name=m.farm.name,
            slug=m.farm.slug,
            region=m.farm.region,
            area_hectares=m.farm.area_hectares,
            latitude=m.farm.latitude,
            longitude=m.farm.longitude,
            currency=m.farm.currency,
            subscription_plan=m.farm.subscription_plan,
            role=m.role,
        )
        for m in memberships
    ]


@api.get("/v1/dashboard/summary", auth=AUTH_METHODS, tags=["Analytics"])
def dashboard_summary(request):
    farm, _ = _resolve_api_tenant(request)
    analytics = compute_dashboard_analytics(farm)
    return {
        "farm_id": farm.id,
        "farm_name": farm.name,
        "currency": farm.currency,
        "monthly_expense": str(analytics["monthly_expense"]),
        "annual_income": str(analytics["annual_income"]),
        "net_balance": str(analytics["net_balance"]),
        "available_workers_count": analytics["available_workers_count"],
        "total_workers_count": analytics["total_workers_count"],
        "done_projects_count": analytics["done_projects_count"],
        "total_projects_count": analytics["total_projects_count"],
        "total_parcels_count": analytics["total_parcels_count"],
        "total_parcel_area": str(analytics["total_parcel_area"]),
        "chart_data": analytics["chart_data"],
    }


@api.get("/v1/weather", auth=AUTH_METHODS, tags=["Climate"])
def farm_weather(request):
    farm, _ = _resolve_api_tenant(request)
    return fetch_farm_weather(farm)


# =========================================================================
# Parcels CRUD
# =========================================================================


@api.get("/v1/parcels", response=list[ParcelOut], auth=AUTH_METHODS, tags=["Parcels"])
def list_parcels(request):
    farm, _ = _resolve_api_tenant(request)
    return list(Parcel.objects.filter(farm=farm))


@api.post("/v1/parcels", response={201: ParcelOut}, auth=AUTH_METHODS, tags=["Parcels"])
def create_parcel(request, payload: ParcelIn):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    parcel = Parcel.objects.create(farm=farm, **payload.model_dump())
    record_activity(farm, request.auth, "farm", f"قطعه زمین «{parcel.name}» از طریق API ثبت شد.")
    return Status(201, parcel)


@api.delete("/v1/parcels/{parcel_id}", response={204: None}, auth=AUTH_METHODS, tags=["Parcels"])
def delete_parcel(request, parcel_id: int):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    parcel = get_object_or_404(Parcel, pk=parcel_id, farm=farm)
    parcel.delete()
    return Status(204, None)


# =========================================================================
# Workers CRUD
# =========================================================================


@api.get("/v1/workers", response=list[WorkerOut], auth=AUTH_METHODS, tags=["Workforce"])
def list_workers(request):
    farm, _ = _resolve_api_tenant(request)
    return list(Worker.objects.filter(farm=farm))


@api.post("/v1/workers", response={201: WorkerOut}, auth=AUTH_METHODS, tags=["Workforce"])
def create_worker(request, payload: WorkerIn):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    worker = Worker.objects.create(farm=farm, **payload.model_dump())
    record_activity(farm, request.auth, "worker", f"کارگر «{worker.name}» از طریق API ثبت شد.")
    return Status(201, worker)


@api.patch("/v1/workers/{worker_id}", response=WorkerOut, auth=AUTH_METHODS, tags=["Workforce"])
def update_worker(request, worker_id: int, payload: WorkerPatch):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    worker = get_object_or_404(Worker, pk=worker_id, farm=farm)
    for attr, val in payload.model_dump(exclude_unset=True).items():
        setattr(worker, attr, val)
    worker.save()
    return worker


@api.delete("/v1/workers/{worker_id}", response={204: None}, auth=AUTH_METHODS, tags=["Workforce"])
def delete_worker(request, worker_id: int):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    worker = get_object_or_404(Worker, pk=worker_id, farm=farm)
    worker.delete()
    return Status(204, None)


# =========================================================================
# Projects CRUD
# =========================================================================


@api.get("/v1/projects", response=list[ProjectOut], auth=AUTH_METHODS, tags=["Operations"])
def list_projects(request):
    farm, _ = _resolve_api_tenant(request)
    return list(Project.objects.filter(farm=farm))


@api.post("/v1/projects", response={201: ProjectOut}, auth=AUTH_METHODS, tags=["Operations"])
def create_project(request, payload: ProjectIn):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    if not (0 <= payload.completion <= 100):
        raise HttpError(400, "completion must be between 0 and 100.")
    parcel = None
    if payload.parcel_id is not None:
        parcel = get_object_or_404(Parcel, pk=payload.parcel_id, farm=farm)

    project = Project.objects.create(
        farm=farm,
        parcel=parcel,
        name=payload.name,
        category=payload.category,
        budget=payload.budget,
        work_hours=payload.work_hours,
        completion=payload.completion,
        due_date=payload.due_date,
    )
    if payload.member_ids:
        valid_workers = Worker.objects.filter(farm=farm, id__in=payload.member_ids)
        project.members.set(valid_workers)
    record_activity(farm, request.auth, "project", f"عملیات «{project.name}» از طریق API ایجاد شد.")
    return Status(201, project)


@api.patch("/v1/projects/{project_id}", response=ProjectOut, auth=AUTH_METHODS, tags=["Operations"])
def update_project(request, project_id: int, payload: ProjectPatch):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    project = get_object_or_404(Project, pk=project_id, farm=farm)
    updates = payload.model_dump(exclude_unset=True)
    if "completion" in updates and not (0 <= updates["completion"] <= 100):
        raise HttpError(400, "completion must be between 0 and 100.")
    for attr, val in updates.items():
        setattr(project, attr, val)
    project.save()
    return project


@api.delete("/v1/projects/{project_id}", response={204: None}, auth=AUTH_METHODS, tags=["Operations"])
def delete_project(request, project_id: int):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    project = get_object_or_404(Project, pk=project_id, farm=farm)
    project.delete()
    return Status(204, None)


# =========================================================================
# Products & Tools
# =========================================================================


@api.get("/v1/products", response=list[ProductOut], auth=AUTH_METHODS, tags=["Inventory"])
def list_products(request):
    farm, _ = _resolve_api_tenant(request)
    return [
        ProductOut(
            id=p.id,
            name=p.name,
            parcel_id=p.parcel_id,
            status=p.status.name,
            budget=p.budget,
            expected_yield_kg=p.expected_yield_kg,
            completion=p.completion,
        )
        for p in Product.objects.filter(farm=farm).select_related("status")
    ]


@api.post("/v1/products", response={201: ProductOut}, auth=AUTH_METHODS, tags=["Inventory"])
def create_product(request, payload: ProductIn):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    ensure_default_lookups()
    status_obj, _ = ProductStatus.objects.get_or_create(name=payload.status_name)
    parcel = get_object_or_404(Parcel, pk=payload.parcel_id, farm=farm) if payload.parcel_id else None
    product = Product.objects.create(
        farm=farm,
        parcel=parcel,
        name=payload.name,
        status=status_obj,
        budget=payload.budget,
        expected_yield_kg=payload.expected_yield_kg,
        completion=payload.completion,
    )
    return Status(
        201,
        ProductOut(
            id=product.id,
            name=product.name,
            parcel_id=product.parcel_id,
            status=product.status.name,
            budget=product.budget,
            expected_yield_kg=product.expected_yield_kg,
            completion=product.completion,
        ),
    )


@api.get("/v1/tools", response=list[ToolOut], auth=AUTH_METHODS, tags=["Inventory"])
def list_tools(request):
    farm, _ = _resolve_api_tenant(request)
    return [
        ToolOut(id=t.id, name=t.name, number=t.number, status=t.status.name)
        for t in Tools.objects.filter(farm=farm).select_related("status")
    ]


@api.post("/v1/tools", response={201: ToolOut}, auth=AUTH_METHODS, tags=["Inventory"])
def create_tool(request, payload: ToolIn):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    ensure_default_lookups()
    status_obj, _ = ToolsStatus.objects.get_or_create(name=payload.status_name)
    tool = Tools.objects.create(farm=farm, name=payload.name, number=payload.number, status=status_obj)
    return Status(201, ToolOut(id=tool.id, name=tool.name, number=tool.number, status=tool.status.name))


# =========================================================================
# Financial Transactions Ledger
# =========================================================================


@api.get("/v1/transactions", response=list[TransactionOut], auth=AUTH_METHODS, tags=["Finance"])
def list_transactions(request):
    farm, _ = _resolve_api_tenant(request)
    return list(FinancialTransaction.objects.filter(farm=farm)[:100])


@api.post("/v1/transactions", response={201: TransactionOut}, auth=AUTH_METHODS, tags=["Finance"])
def create_transaction_api(request, payload: TransactionIn):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_finance")
    if payload.tx_type not in {FinancialTransaction.TxType.INCOME, FinancialTransaction.TxType.EXPENSE}:
        raise HttpError(400, "tx_type must be 'income' or 'expense'.")
    if payload.amount <= 0:
        raise HttpError(400, "amount must be positive.")

    card = get_object_or_404(Card, pk=payload.card_id, farm=farm) if payload.card_id else None
    project = get_object_or_404(Project, pk=payload.project_id, farm=farm) if payload.project_id else None
    product = get_object_or_404(Product, pk=payload.product_id, farm=farm) if payload.product_id else None

    tx = create_financial_transaction(
        farm=farm,
        actor=request.auth,
        tx_type=payload.tx_type,
        category=payload.category,
        title=payload.title,
        amount=payload.amount,
        card=card,
        project=project,
        product=product,
        notes=payload.notes,
    )
    return Status(201, tx)
