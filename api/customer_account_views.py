import logging
from datetime import date
from decimal import Decimal

from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .commerce_views import payload_items
from .models import (
    Customer, Invoice, Notification, Order, OrderItem, Product, ProductInventory,
)
from .permissions import IsCustomer
from .utils import next_number, record_data, records_data

logger = logging.getLogger(__name__)


def linked_customer(user):
    return Customer.objects.filter(user=user).first()


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsCustomer])
def my_account(request):
    customer = linked_customer(request.user)
    if not customer:
        return Response({"message": "حساب شما هنوز به هیچ پرونده مشتری وصل نشده. لطفاً با کارخانه تماس بگیرید تا این کار انجام شود."}, status=404)
    orders = customer.orders.order_by("-created_at")
    invoices = customer.invoices.order_by("-date")
    payments = customer.payments.order_by("-date")
    total_purchases = sum((invoice.total_amount for invoice in invoices), Decimal("0"))
    total_paid = sum((payment.amount for payment in payments), Decimal("0"))
    return Response({
        "customer": record_data(customer), "orders": records_data(orders),
        "invoices": records_data(invoices), "payments": records_data(payments),
        "financial": {"total_purchases": total_purchases, "total_paid": total_paid,
                      "balance": total_purchases - total_paid},
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsCustomer])
def my_catalog(request):
    rows = Product.objects.filter(is_active=True).order_by("name")
    return Response([{
        "id": row.pk, "product_code": row.product_code, "name": row.name,
        "category_id": row.category_id, "weight": row.weight, "image_path": row.image_path,
    } for row in rows])


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsCustomer])
def my_order_create(request):
    customer = linked_customer(request.user)
    if not customer:
        return Response({"message": "حساب شما هنوز به هیچ پرونده مشتری وصل نشده. لطفاً با کارخانه تماس بگیرید."}, status=404)
    items = payload_items(request.data.get("items"))
    if not items:
        return Response({"message": "حداقل یک محصول انتخاب کنید."}, status=400)
    number = next_number(Order.objects.all(), "order_number")
    with transaction.atomic():
        order = Order.objects.create(
            order_number=number, customer=customer, order_date=date.today(),
            status="registered", source="customer", note=request.data.get("note") or None,
        )
        for item in items:
            OrderItem.objects.create(
                order=order, product_id=item.get("product_id"),
                description=item.get("description") or None, quantity=item.get("quantity") or 1,
                note=item.get("note") or None,
            )
    try:
        Notification.objects.create(type="new_order", message=f"شما یک سفارش تازه از {customer.name} دریافت کردید", order=order)
    except Exception:
        logger.exception("Could not create an order notification for order %s", order.pk)
    return Response({"id": order.pk, "order_number": number, "message": "سفارش شما با موفقیت ثبت شد."}, status=201)


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsCustomer])
def my_invoice(request, invoice_id):
    customer = linked_customer(request.user)
    if not customer:
        return Response({"message": "حساب شما هنوز به هیچ پرونده مشتری وصل نشده."}, status=404)
    invoice = Invoice.objects.filter(pk=invoice_id, customer=customer).select_related("customer").first()
    if not invoice:
        return Response({"message": "فاکتور یافت نشد."}, status=404)
    data = record_data(invoice)
    data["customer_name"] = customer.name
    return Response({"invoice": data, "items": records_data(invoice.items.order_by("row_number"))})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsCustomer])
def my_stock(request):
    rows = Product.objects.filter(is_active=True).select_related("category").order_by("name")
    result = []
    for product in rows:
        stock = ProductInventory.objects.filter(product=product).values_list("quantity", flat=True).first() or 0
        result.append({
            "id": product.pk, "product_code": product.product_code, "name": product.name,
            "image_path": product.image_path,
            "category_name": product.category.name if product.category_id else None,
            "available": float(stock) > 0,
        })
    return Response(result)
