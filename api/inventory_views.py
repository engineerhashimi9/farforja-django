from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Product, ProductInventory, RawMaterial, RawMaterialLog
from .permissions import IsAdminOrOwner, IsWorkerOrAbove
from .utils import records_data


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def raw_materials(request):
    if request.method == "GET":
        return Response(records_data(RawMaterial.objects.order_by("name")))
    data = request.data
    row = RawMaterial.objects.create(name=data.get("name"), stock=data.get("stock") or 0, unit=data.get("unit"), min_stock=data.get("min_stock") or 0)
    return Response({"id": row.pk, "message": "ماده اولیه اضافه شد."}, status=201)


@api_view(["PUT", "DELETE"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def raw_material_update(request, material_id):
    row = RawMaterial.objects.filter(pk=material_id).first()
    if not row:
        return Response({"message": "ماده اولیه یافت نشد."}, status=404)
    if request.method == "DELETE":
        with transaction.atomic():
            RawMaterialLog.objects.filter(material=row).delete()
            row.delete()
        return Response({"message": "ماده اولیه حذف شد."})
    for name in ("name", "stock", "unit", "min_stock"):
        if name in request.data:
            setattr(row, name, request.data[name])
    row.save()
    return Response({"message": "ماده اولیه بروزرسانی شد."})


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def raw_material_log(request):
    material_id = request.data.get("material_id")
    try:
        change_amount = Decimal(str(request.data.get("change_amount")))
    except (TypeError, ValueError, InvalidOperation):
        return Response({"message": "مقدار تغییر موجودی معتبر نیست."}, status=400)
    if not change_amount.is_finite():
        return Response({"message": "مقدار تغییر موجودی معتبر نیست."}, status=400)
    with transaction.atomic():
        row = RawMaterial.objects.select_for_update().filter(pk=material_id).first()
        if not row:
            return Response({"message": "ماده اولیه یافت نشد."}, status=404)
        row.stock = row.stock + change_amount
        row.save(update_fields=["stock"])
        RawMaterialLog.objects.create(material=row, change_amount=change_amount, balance_after=row.stock, reason=request.data.get("reason") or None, date=request.data.get("date") or date.today())
    return Response({"message": "موجودی بروزرسانی شد.", "new_stock": row.stock})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def raw_material_usage(request, material_id):
    count = RawMaterialLog.objects.filter(material_id=material_id).count()
    return Response({"hasHistory": count > 0, "counts": {"تراکنش انبار": count}})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def low_stock(request):
    return Response(records_data(RawMaterial.objects.filter(stock__lte=F("min_stock")).order_by("name")))


@api_view(["GET", "PUT"])
@permission_classes([IsAuthenticated, IsWorkerOrAbove])
def product_inventory(request):
    if request.method == "PUT":
        if request.user.role not in {"owner", "admin"}:
            return Response({"detail": "شما دسترسی به این بخش را ندارید."}, status=403)
        product_id = request.data.get("product_id")
        if not Product.objects.filter(pk=product_id).exists():
            return Response({"message": "محصول یافت نشد."}, status=404)
        row, _ = ProductInventory.objects.update_or_create(product_id=product_id, defaults={
            "quantity": request.data.get("quantity") or 0,
            "total_weight": request.data.get("total_weight") or 0,
        })
        return Response({"message": "موجودی محصول بروزرسانی شد.", "id": row.pk})
    products = Product.objects.filter(is_active=True).select_related("category").order_by("name")
    inventory = {row.product_id: row for row in ProductInventory.objects.filter(product__in=products)}
    return Response([{
        "product_id": row.pk, "name": row.name, "product_code": row.product_code,
        "category_name": row.category.name if row.category_id else None,
        "quantity": inventory[row.pk].quantity if row.pk in inventory else 0,
        "total_weight": inventory[row.pk].total_weight if row.pk in inventory else 0,
    } for row in products])


