import base64
import json
import time
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path

import qrcode
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .media_utils import save_optimized_image
from .models import Invoice, InvoiceItem, Order, OrderItem, Product, ProductCategory, ProductInventory, Setting
from .permissions import IsAdminOrOwner
from .utils import bool_value, next_number, record_data, records_data


def payload_items(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return []
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def decimal_value(value):
    number = Decimal(str(value or 0))
    if not number.is_finite():
        raise InvalidOperation
    return number


def save_uploaded_file(upload, folder):
    filename = f"{time.time_ns()}-{Path(upload.name).name}"
    destination = Path(settings.MEDIA_ROOT) / folder
    destination.mkdir(parents=True, exist_ok=True)
    with (destination / filename).open("wb") as target:
        for chunk in upload.chunks():
            target.write(chunk)
    return f"/uploads/{folder}/{filename}"


def invoice_totals(items, total_weight):
    billable_items = [item for item in items if item.get("item_name")]
    if total_weight in (None, ""):
        total_weight = sum(
            (decimal_value(item.get("weight")) for item in billable_items),
            Decimal("0"),
        )
    else:
        total_weight = decimal_value(total_weight)
    total_amount = sum(
        (decimal_value(item.get("total_price")) for item in billable_items),
        Decimal("0"),
    )
    return total_weight, total_amount


def invoice_qr_data(settings_values, request_data, factory_name):
    value = json.dumps(
        {
            "factory": factory_name,
            "phone": request_data.get("factory_phone") or settings_values.get("factory_phone"),
            "catalog": settings_values.get("catalog_url", ""),
        },
        ensure_ascii=False,
    )
    image = qrcode.make(value)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def with_category(row):
    data = record_data(row)
    data["category_name"] = row.category.name if row.category_id else None
    return data


@api_view(["GET"])
@permission_classes([AllowAny])
def products_public(request):
    rows = Product.objects.filter(is_active=True).select_related("category").order_by("category__name", "name")
    return Response([{"id": p.pk, "name": p.name, "weight": p.weight, "height": p.height, "width": p.width,
                      "image_path": p.image_path, "description": p.description,
                      "category_name": p.category.name if p.category_id else None} for p in rows])


@api_view(["GET"])
@permission_classes([AllowAny])
def product_categories(request):
    return Response(records_data(ProductCategory.objects.order_by("name")))


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def products_list_or_create(request):
    if request.method == "GET":
        rows = Product.objects.filter(is_active=True).select_related("category").order_by("name")
        return Response([with_category(product) for product in rows])

    data = request.data
    image = request.FILES.get("image")
    image_path = None
    if image:
        if image.size > 5 * 1024 * 1024:
            return Response({"message": "حجم تصویر بیش از حد مجاز است."}, status=400)
        image_path = save_optimized_image(image, "products", f"{time.time_ns()}.jpg", (1200, 1200))
    try:
        with transaction.atomic():
            product = Product.objects.create(
                product_code=data.get("product_code"), name=data.get("name"),
                category_id=data.get("category_id") or None, weight=data.get("weight") or None,
                height=data.get("height") or None, width=data.get("width") or None,
                price=data.get("price") or 0, image_path=image_path,
                description=data.get("description") or None, is_custom=bool_value(data.get("is_custom")), note=data.get("note") or None,
            )
            ProductInventory.objects.get_or_create(product=product)
    except IntegrityError:
        return Response({"message": "کد محصول قبلاً استفاده شده است."}, status=400)
    return Response({"id": product.pk, "message": "محصول اضافه شد."}, status=201)


@api_view(["GET", "PUT", "DELETE"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def product_detail(request, product_id):
    product = Product.objects.filter(pk=product_id).first()
    if not product:
        return Response({"message": "محصول یافت نشد."}, status=404)
    if request.method == "GET":
        return Response(with_category(product))
    if request.method == "DELETE":
        product.is_active = False
        product.save(update_fields=["is_active"])
        return Response({"message": "محصول حذف شد."})
    data = request.data
    fields = {"name": "name", "category_id": "category_id", "weight": "weight", "height": "height", "width": "width",
              "description": "description", "note": "note"}
    for key, field in fields.items():
        if key in data:
            setattr(product, field, data[key] or None)
    if "is_custom" in data:
        product.is_custom = bool_value(data.get("is_custom"))
    if "is_active" in data:
        product.is_active = bool_value(data.get("is_active"))
    image = request.FILES.get("image")
    if image:
        if image.size > 5 * 1024 * 1024:
            return Response({"message": "حجم تصویر بیش از حد مجاز است."}, status=400)
        product.image_path = save_optimized_image(image, "products", f"{time.time_ns()}.jpg", (1200, 1200))
    product.save()
    return Response({"message": "محصول بروزرسانی شد."})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def order_next_number(request):
    return Response({"next": next_number(Order.objects.all(), "order_number")})


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def orders_list_or_create(request):
    if request.method == "GET":
        rows = Order.objects.select_related("customer").order_by("-created_at")
        if request.query_params.get("status"):
            rows = rows.filter(status=request.query_params["status"])
        result = []
        for row in rows:
            data = record_data(row)
            data["customer_name"] = row.customer.name if row.customer_id else None
            result.append(data)
        return Response(result)
    data = request.data
    items = payload_items(data.get("items"))
    sample = request.FILES.get("sample_image")
    design = request.FILES.get("design_file")
    sample_path = save_optimized_image(sample, "orders", f"sample-{time.time_ns()}.jpg", (1600, 1600)) if sample and sample.content_type and sample.content_type.startswith("image/") else None
    design_path = save_uploaded_file(design, "orders") if design else None
    number = str(data.get("order_number") or "").strip() or next_number(Order.objects.all(), "order_number")
    try:
        with transaction.atomic():
            order = Order.objects.create(order_number=number, bill_number=data.get("bill_number") or None,
                customer_id=data.get("customer_id") or None, order_date=data.get("order_date") or timezone.localdate(),
                delivery_date=data.get("delivery_date") or None, note=data.get("note") or None,
                extra_notes=data.get("extra_notes") or None, sample_image=sample_path, design_file=design_path)
            for item in items:
                OrderItem.objects.create(order=order, product_id=item.get("product_id") or None,
                    description=item.get("description") or None, quantity=item.get("quantity") or 1,
                    weight=item.get("weight") or 0, unit_price=item.get("unit_price") or 0,
                    total_price=item.get("total_price") or 0, note=item.get("note") or None)
    except IntegrityError:
        return Response({"message": "این شمارهٔ سفارش قبلاً استفاده شده است."}, status=400)
    return Response({"id": order.pk, "message": "سفارش ثبت شد."}, status=201)


@api_view(["GET", "DELETE"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def order_detail(request, order_id):
    order = Order.objects.filter(pk=order_id).select_related("customer").first()
    if not order:
        return Response({"message": "سفارش یافت نشد."}, status=404)
    if request.method == "DELETE":
        order.delete()
        return Response({"message": "سفارش حذف شد."})
    data = record_data(order)
    data["customer_name"] = order.customer.name if order.customer_id else None
    data["customer_phone"] = order.customer.phone if order.customer_id else None
    items = []
    for item in order.items.select_related("product"):
        row = record_data(item)
        row["product_name"] = item.product.name if item.product_id else None
        items.append(row)
    return Response({"order": data, "items": items})


@api_view(["PATCH"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def order_status(request, order_id):
    order = Order.objects.filter(pk=order_id).first()
    if not order:
        return Response({"message": "سفارش یافت نشد."}, status=404)
    order.status = request.data.get("status", order.status)
    order.save(update_fields=["status"])
    return Response({"message": "وضعیت سفارش بروزرسانی شد."})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def order_usage(request, order_id):
    count = Invoice.objects.filter(order_id=order_id).count()
    return Response({"hasHistory": count > 0, "counts": {"فاکتور": count}})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def invoice_next_number(request):
    return Response({"next": next_number(Invoice.objects.all(), "bill_number")})


def invoice_data(invoice):
    result = record_data(invoice)
    result["customer_name"] = invoice.customer.name if invoice.customer_id else invoice.customer_name_text
    result["customer_phone"] = invoice.customer.phone if invoice.customer_id else None
    return result


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def invoices_list_or_create(request):
    if request.method == "GET":
        rows = Invoice.objects.select_related("customer").order_by("-date", "-id")
        return Response([invoice_data(row) for row in rows])
    data = request.data
    customer_id = data.get("customer_id") or None
    name_text = str(data.get("customer_name_text") or "").strip()
    if not customer_id and not name_text:
        return Response({"message": "مشتری را از لیست انتخاب کنید یا نام او را بنویسید."}, status=400)
    items = payload_items(data.get("items"))[:20]
    try:
        total_weight, total_amount = invoice_totals(items, data.get("total_weight"))
    except (InvalidOperation, ValueError):
        return Response({"message": "مقادیر فاکتور معتبر نیست."}, status=400)
    settings_values = {r.setting_key: r.setting_value for r in Setting.objects.filter(setting_key__in=["catalog_url", "factory_phone", "factory_name", "factory_address"])}
    factory_name = data.get("factory_name") or settings_values.get("factory_name") or "کارخانه میلاد فرفورژه"
    qr_data = invoice_qr_data(settings_values, data, factory_name)
    number = str(data.get("bill_number") or "").strip() or next_number(Invoice.objects.all(), "bill_number")
    try:
        with transaction.atomic():
            invoice = Invoice.objects.create(bill_number=number, customer_id=customer_id, customer_name_text=None if customer_id else name_text,
                order_id=data.get("order_id") or None, date=data.get("date") or timezone.localdate(), factory_name=factory_name,
                factory_address=data.get("factory_address") or settings_values.get("factory_address"),
                factory_phone=data.get("factory_phone") or settings_values.get("factory_phone"),
                total_quantity=str(data.get("total_quantity")) if data.get("total_quantity") not in (None, "") else None,
                total_weight=total_weight, total_amount=total_amount, notes=data.get("notes") or None, qr_data=qr_data,
                show_total_weight=bool_value(data.get("show_total_weight"), True), show_total_quantity=bool_value(data.get("show_total_quantity"), True))
            for index, item in enumerate(items, 1):
                InvoiceItem.objects.create(invoice=invoice, row_number=index, item_name=item.get("item_name") or None,
                    specifications=item.get("specifications") or None, weight=item.get("weight") or None,
                    quantity=item.get("quantity") or None, unit_price=item.get("unit_price") or None,
                    total_price=item.get("total_price") or None)
    except IntegrityError:
        return Response({"message": "این شمارهٔ بل قبلاً استفاده شده است."}, status=400)
    return Response({"id": invoice.pk, "bill_number": number, "message": "فاکتور ثبت شد."}, status=201)


@api_view(["GET", "PUT", "DELETE"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def invoice_detail(request, invoice_id):
    invoice = Invoice.objects.filter(pk=invoice_id).select_related("customer").first()
    if not invoice:
        return Response({"message": "فاکتور یافت نشد."}, status=404)
    if request.method == "GET":
        return Response({"invoice": invoice_data(invoice), "items": records_data(invoice.items.order_by("row_number"))})
    if request.method == "DELETE":
        invoice.delete()
        return Response({"message": "فاکتور حذف شد."})
    data = request.data
    customer_id = data.get("customer_id") or None
    name_text = str(data.get("customer_name_text") or "").strip()
    if not customer_id and not name_text:
        return Response({"message": "مشتری را از لیست انتخاب کنید یا نام او را بنویسید."}, status=400)
    items = payload_items(data.get("items"))[:20]
    try:
        total_weight, total_amount = invoice_totals(items, data.get("total_weight"))
    except (InvalidOperation, ValueError):
        return Response({"message": "مقادیر فاکتور معتبر نیست."}, status=400)
    try:
        with transaction.atomic():
            invoice.bill_number = str(data.get("bill_number") or invoice.bill_number).strip()
            invoice.customer_id = customer_id
            invoice.customer_name_text = None if customer_id else name_text
            invoice.order_id = data.get("order_id") or None
            invoice.date = data.get("date") or invoice.date
            invoice.notes = data.get("notes") or None
            invoice.total_quantity = str(data.get("total_quantity")) if data.get("total_quantity") not in (None, "") else None
            invoice.total_weight, invoice.total_amount = total_weight, total_amount
            invoice.show_total_weight = bool_value(data.get("show_total_weight"), True)
            invoice.show_total_quantity = bool_value(data.get("show_total_quantity"), True)
            invoice.save()
            invoice.items.all().delete()
            for index, item in enumerate(items, 1):
                if item.get("item_name"):
                    InvoiceItem.objects.create(invoice=invoice, row_number=index, item_name=item.get("item_name"), specifications=item.get("specifications") or None,
                        weight=item.get("weight") or None, quantity=item.get("quantity") or None,
                        unit_price=item.get("unit_price") or None, total_price=item.get("total_price") or None)
    except IntegrityError:
        return Response({"message": "این شمارهٔ بل قبلاً استفاده شده است."}, status=400)
    return Response({"message": "فاکتور بروزرسانی شد."})
