from django.urls import path

from website import views

app_name = "website"

urlpatterns = [
    # Main Classic Orchard Pages
    path("", views.dashboard_view, name="dashboard"),
    path("billing/", views.billing_view, name="billing"),
    path("billing", views.billing_view),
    path("notifications/", views.notifications_view, name="notifications"),
    path("notifications", views.notifications_view),
    path("tables/", views.tables_view, name="tables"),
    path("tables", views.tables_view),
    path("weather/", views.weather_view, name="weather"),
    path("weather", views.weather_view),
    path("settings/farm/", views.farm_settings_view, name="farm-settings"),

    # Multi-Tenant Farm Switching & Creation
    path("farms/switch/", views.farm_switch_view, name="farm-switch"),
    path("farms/create/", views.farm_create_view, name="farm-create"),

    # In-App CRUD: Parcels
    path("parcels/add/", views.parcel_create_view, name="parcel-create"),
    path("parcels/<int:pk>/edit/", views.parcel_edit_view, name="parcel-edit"),
    path("parcels/<int:pk>/delete/", views.parcel_delete_view, name="parcel-delete"),

    # In-App CRUD: Workers
    path("workers/add/", views.worker_create_view, name="worker-create"),
    path("workers/<int:pk>/edit/", views.worker_edit_view, name="worker-edit"),
    path("workers/<int:pk>/delete/", views.worker_delete_view, name="worker-delete"),

    # In-App CRUD: Projects
    path("projects/add/", views.project_create_view, name="project-create"),
    path("projects/<int:pk>/edit/", views.project_edit_view, name="project-edit"),
    path("projects/<int:pk>/delete/", views.project_delete_view, name="project-delete"),

    # In-App CRUD: Products
    path("products/add/", views.product_create_view, name="product-create"),
    path("products/<int:pk>/edit/", views.product_edit_view, name="product-edit"),
    path("products/<int:pk>/delete/", views.product_delete_view, name="product-delete"),

    # In-App CRUD: Tools
    path("tools/add/", views.tool_create_view, name="tool-create"),
    path("tools/<int:pk>/edit/", views.tool_edit_view, name="tool-edit"),
    path("tools/<int:pk>/delete/", views.tool_delete_view, name="tool-delete"),

    # In-App CRUD: Billing & Financial Ledger
    path("cards/add/", views.card_create_view, name="card-create"),
    path("cards/<int:pk>/edit/", views.card_edit_view, name="card-edit"),
    path("cards/<int:pk>/delete/", views.card_delete_view, name="card-delete"),
    path("transactions/add/", views.transaction_create_view, name="transaction-create"),

    # In-App CRUD: Alerts
    path("alerts/add/", views.alert_create_view, name="alert-create"),
    path("alerts/<int:pk>/read/", views.alert_mark_read_view, name="alert-read"),
    path("alerts/read-all/", views.alert_mark_all_read_view, name="alert-read-all"),
    path("alerts/<int:pk>/delete/", views.alert_delete_view, name="alert-delete"),

    # Commercial CSV Exports
    path("export/transactions.csv", views.export_transactions_csv, name="export-transactions-csv"),
    path("export/tables.csv", views.export_tables_csv, name="export-tables-csv"),
]
