from django.urls import path

from . import (
    auth_views,
    commerce_views,
    customer_account_views,
    customer_views,
    finance_views,
    inventory_views,
    site_views,
    user_views,
    worker_admin_views,
    worker_views,
)

urlpatterns = [
    path("auth/login", auth_views.login),
    path("auth/register", auth_views.register),
    path("auth/me", auth_views.get_me),

    path("users", user_views.users_list),
    path("users/<int:user_id>/approve", user_views.user_approve),
    path("users/<int:user_id>/link-customer", user_views.user_link_customer),
    path("users/<int:user_id>/link-worker", user_views.user_link_worker),
    path("users/<int:user_id>", user_views.user_detail),

    path("me/worker", worker_views.my_worker_panel),
    path("me/worker/ledger", worker_views.my_worker_ledger),
    path("me/account", customer_account_views.my_account),
    path("me/catalog", customer_account_views.my_catalog),
    path("me/orders", customer_account_views.my_order_create),
    path("me/invoices/<int:invoice_id>", customer_account_views.my_invoice),
    path("me/stock", customer_account_views.my_stock),

    path("notes/recipients", site_views.notes_recipients),
    path("notes/received", site_views.notes_received),
    path("notes/received/<int:note_id>", site_views.note_leave),
    path("notes/unread-count", site_views.notes_unread),
    path("notes/files/<int:file_id>/download", site_views.note_file_download),
    path("notes/files/<int:file_id>", site_views.note_file_edit),
    path("notes/<int:note_id>/files", site_views.note_files_add),
    path("notes/<int:note_id>", site_views.note_detail),
    path("notes", site_views.note_collection),

    path("worker/products", worker_views.worker_products),

    path("hero", site_views.hero_collection),
    path("hero/<int:hero_id>", site_views.hero_delete),
    path("site/settings", site_views.site_settings),
    path("site/logo", site_views.site_logo),

    path("workers/day-entry", worker_views.worker_day_entry),
    path("workers/attendance", worker_admin_views.worker_attendance_save),
    path("workers/advances", worker_admin_views.worker_advance),
    path("workers/payments", worker_admin_views.worker_payment),
    path("workers/<int:worker_id>/day", worker_views.worker_day),
    path("workers/<int:worker_id>/ledger", worker_views.worker_ledger),
    path("workers/<int:worker_id>/payments/<int:payment_id>", worker_views.worker_payment_delete),
    path("workers/<int:worker_id>/attendance", worker_admin_views.worker_attendance_list),
    path("workers/<int:worker_id>/report", worker_admin_views.worker_report),
    path("workers/<int:worker_id>/usage", worker_admin_views.worker_usage),
    path("workers/<int:worker_id>", worker_admin_views.worker_detail),
    path("workers", worker_admin_views.workers_list_or_create),

    path("customers/payments", customer_views.customer_payment),
    path("customers/<int:customer_id>/usage", customer_views.customer_usage),
    path("customers/<int:customer_id>", customer_views.customer_detail),
    path("customers", customer_views.customers_list_or_create),

    path("notifications/read-all", site_views.notification_read),
    path("notifications/<int:notification_id>/read", site_views.notification_read),
    path("notifications", site_views.notifications_list),

    path("products/public", commerce_views.products_public),
    path("products/categories", commerce_views.product_categories),
    path("products/<int:product_id>", commerce_views.product_detail),
    path("products", commerce_views.products_list_or_create),

    path("orders/next-number", commerce_views.order_next_number),
    path("orders/<int:order_id>/status", commerce_views.order_status),
    path("orders/<int:order_id>/usage", commerce_views.order_usage),
    path("orders/<int:order_id>", commerce_views.order_detail),
    path("orders", commerce_views.orders_list_or_create),

    path("invoices/next-number", commerce_views.invoice_next_number),
    path("invoices/<int:invoice_id>", commerce_views.invoice_detail),
    path("invoices", commerce_views.invoices_list_or_create),

    path("finance/income/<int:row_id>", finance_views.income_delete),
    path("finance/income", finance_views.income_list_or_create),
    path("finance/factory-expenses/<int:row_id>", finance_views.factory_expense_delete),
    path("finance/factory-expenses", finance_views.factory_expenses),
    path("finance/home-expenses/<int:row_id>", finance_views.home_expense_delete),
    path("finance/home-expenses", finance_views.home_expenses),
    path("finance/dashboard", finance_views.finance_dashboard),

    path("inventory/raw/log", inventory_views.raw_material_log),
    path("inventory/raw/<int:material_id>/usage", inventory_views.raw_material_usage),
    path("inventory/raw/<int:material_id>", inventory_views.raw_material_update),
    path("inventory/raw", inventory_views.raw_materials),
    path("inventory/low-stock", inventory_views.low_stock),
    path("inventory/products", inventory_views.product_inventory),
]
