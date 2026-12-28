from django.db import models
from django.utils import timezone


class ExistingTable(models.Model):
    """Django mapping for tables owned by the existing Supabase schema."""

    id = models.BigAutoField(primary_key=True)

    class Meta:
        abstract = True
        managed = False


class AppUser(ExistingTable):
    name = models.CharField(max_length=150)
    email = models.EmailField(max_length=255, unique=True)
    password_hash = models.CharField(max_length=255)
    role = models.CharField(max_length=50, default="customer")
    is_approved = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    custom_permissions = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "users"


class Customer(ExistingTable):
    customer_code = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=100, null=True, blank=True)
    address = models.TextField(null=True, blank=True)
    user = models.OneToOneField(
        AppUser,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        db_column="user_id",
        related_name="customer_profile",
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "customers"


class Worker(ExistingTable):
    worker_code = models.CharField(max_length=80, unique=True)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=100, null=True, blank=True)
    address = models.TextField(null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=30, default="active")
    work_type = models.CharField(max_length=20, default="daily")
    hourly_rate = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    daily_rate = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    day_hours = models.DecimalField(max_digits=4, decimal_places=1, default=8)
    user = models.ForeignKey(
        AppUser,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        db_column="user_id",
        related_name="worker_profiles",
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "workers"


class ProductCategory(ExistingTable):
    name = models.CharField(max_length=150, unique=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "product_categories"


class Product(ExistingTable):
    product_code = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=200)
    category = models.ForeignKey(
        ProductCategory,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        db_column="category_id",
        related_name="products",
    )
    weight = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    height = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    width = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    image_path = models.TextField(null=True, blank=True)
    description = models.TextField(null=True, blank=True)
    is_custom = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    note = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "products"


class ProductInventory(ExistingTable):
    product = models.OneToOneField(
        Product,
        on_delete=models.DO_NOTHING,
        db_column="product_id",
        related_name="inventory",
    )
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_weight = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "product_inventory"


class Order(ExistingTable):
    order_number = models.CharField(max_length=80, unique=True)
    bill_number = models.CharField(max_length=80, null=True, blank=True)
    customer = models.ForeignKey(
        Customer,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        db_column="customer_id",
        related_name="orders",
    )
    order_date = models.DateField(default=timezone.localdate)
    delivery_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=40, default="pending")
    source = models.CharField(max_length=40, default="staff")
    note = models.TextField(null=True, blank=True)
    extra_notes = models.TextField(null=True, blank=True)
    sample_image = models.TextField(null=True, blank=True)
    design_file = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "orders"


class OrderItem(ExistingTable):
    order = models.ForeignKey(
        Order,
        on_delete=models.DO_NOTHING,
        db_column="order_id",
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        db_column="product_id",
    )
    description = models.TextField(null=True, blank=True)
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    weight = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    note = models.TextField(null=True, blank=True)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "order_items"


class Invoice(ExistingTable):
    bill_number = models.CharField(max_length=80, unique=True)
    customer = models.ForeignKey(
        Customer,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        db_column="customer_id",
        related_name="invoices",
    )
    customer_name_text = models.CharField(max_length=150, null=True, blank=True)
    order = models.ForeignKey(
        Order,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        db_column="order_id",
        related_name="invoices",
    )
    date = models.DateField(default=timezone.localdate)
    factory_name = models.CharField(max_length=150, null=True, blank=True)
    factory_address = models.CharField(max_length=255, null=True, blank=True)
    factory_phone = models.CharField(max_length=100, null=True, blank=True)
    total_quantity = models.CharField(max_length=50, null=True, blank=True)
    total_weight = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    notes = models.TextField(null=True, blank=True)
    qr_data = models.TextField(null=True, blank=True)
    show_total_weight = models.BooleanField(default=True)
    show_total_quantity = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "invoices"


class InvoiceItem(ExistingTable):
    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.DO_NOTHING,
        db_column="invoice_id",
        related_name="items",
    )
    row_number = models.IntegerField()
    item_name = models.CharField(max_length=200, null=True, blank=True)
    specifications = models.CharField(max_length=255, null=True, blank=True)
    weight = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    quantity = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    total_price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "invoice_items"


class CustomerPayment(ExistingTable):
    customer = models.ForeignKey(
        Customer,
        on_delete=models.DO_NOTHING,
        db_column="customer_id",
        related_name="payments",
    )
    invoice = models.ForeignKey(
        Invoice,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        db_column="invoice_id",
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    date = models.DateField(default=timezone.localdate)
    note = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "customer_payments"


class WorkerAttendance(ExistingTable):
    worker = models.ForeignKey(
        Worker,
        on_delete=models.DO_NOTHING,
        db_column="worker_id",
        related_name="attendance",
    )
    date = models.DateField()
    status = models.CharField(max_length=30, default="present")
    day_part = models.CharField(max_length=10, null=True, blank=True)
    hours_worked = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    wage_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    note = models.TextField(null=True, blank=True)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "worker_attendance"
        unique_together = (("worker", "date"),)


class WorkerAdvance(ExistingTable):
    worker = models.ForeignKey(
        Worker,
        on_delete=models.DO_NOTHING,
        db_column="worker_id",
        related_name="advances",
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    date = models.DateField(default=timezone.localdate)
    note = models.TextField(null=True, blank=True)
    kind = models.CharField(max_length=20, default="advance")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "worker_advances"


class WorkerPayment(ExistingTable):
    worker = models.ForeignKey(
        Worker,
        on_delete=models.DO_NOTHING,
        db_column="worker_id",
        related_name="payments",
    )
    period_start = models.DateField()
    period_end = models.DateField()
    total_hours = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_salary = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    advance_paid = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    lunch_cost = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    debt = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    net_payable = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    note = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "worker_payments"


class WorkerActivity(ExistingTable):
    worker = models.ForeignKey(
        Worker,
        on_delete=models.DO_NOTHING,
        db_column="worker_id",
        related_name="activities",
    )
    activity = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "worker_activities"


class WorkerContractJob(ExistingTable):
    worker = models.ForeignKey(
        Worker,
        on_delete=models.DO_NOTHING,
        db_column="worker_id",
        related_name="contract_jobs",
    )
    work_date = models.DateField()
    job_type = models.CharField(max_length=50)
    job_label = models.CharField(max_length=100, null=True, blank=True)
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit = models.CharField(max_length=20, default="kg")
    unit_label = models.CharField(max_length=50, null=True, blank=True)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    note = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "worker_contract_jobs"


class RawMaterial(ExistingTable):
    name = models.CharField(max_length=200)
    stock = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    unit = models.CharField(max_length=50)
    min_stock = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "raw_materials"


class RawMaterialLog(ExistingTable):
    material = models.ForeignKey(
        RawMaterial,
        on_delete=models.DO_NOTHING,
        db_column="material_id",
        related_name="logs",
    )
    change_amount = models.DecimalField(max_digits=14, decimal_places=2)
    balance_after = models.DecimalField(max_digits=14, decimal_places=2)
    reason = models.TextField(null=True, blank=True)
    date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "raw_material_logs"


class IncomeRecord(ExistingTable):
    type = models.CharField(max_length=100)
    invoice = models.ForeignKey(
        Invoice,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        db_column="invoice_id",
        related_name="income_records",
    )
    customer = models.ForeignKey(
        Customer,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        db_column="customer_id",
        related_name="income_records",
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    date = models.DateField(default=timezone.localdate)
    description = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "income_records"


class FactoryExpense(ExistingTable):
    type = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    date = models.DateField(default=timezone.localdate)
    description = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "factory_expenses"


class HomeExpense(ExistingTable):
    type = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    date = models.DateField(default=timezone.localdate)
    description = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "home_expenses"


class Setting(ExistingTable):
    id = None
    setting_key = models.CharField(max_length=100, primary_key=True)
    setting_value = models.TextField(null=True, blank=True)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "settings"


class HeroImage(ExistingTable):
    image_path = models.TextField()
    sort_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "hero_images"


class Notification(ExistingTable):
    type = models.CharField(max_length=30)
    message = models.CharField(max_length=255)
    order = models.ForeignKey(
        Order,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        db_column="order_id",
        related_name="notifications",
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "notifications"


class Note(ExistingTable):
    user = models.ForeignKey(
        AppUser,
        on_delete=models.DO_NOTHING,
        db_column="user_id",
        related_name="notes",
    )
    title = models.CharField(max_length=200)
    body = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "notes"


class NoteShare(models.Model):
    id = models.BigAutoField(primary_key=True)
    note = models.ForeignKey(
        Note,
        on_delete=models.DO_NOTHING,
        db_column="note_id",
        related_name="shares",
    )
    user = models.ForeignKey(
        AppUser,
        on_delete=models.DO_NOTHING,
        db_column="user_id",
        related_name="note_shares",
    )
    is_read = models.BooleanField(default=False)
    shared_at = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "note_shares"
        unique_together = (("note", "user"),)


class NoteFile(ExistingTable):
    note = models.ForeignKey(
        Note,
        on_delete=models.DO_NOTHING,
        db_column="note_id",
        related_name="files",
    )
    display_name = models.CharField(max_length=200)
    original_name = models.CharField(max_length=255, null=True, blank=True)
    mime_type = models.CharField(max_length=120, null=True, blank=True)
    size = models.BigIntegerField(default=0)
    file_data = models.BinaryField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta(ExistingTable.Meta):
        abstract = False
        db_table = "note_files"
