from datetime import date

from django.db import IntegrityError, transaction
from django.db.models import Sum
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Customer, CustomerPayment, Invoice, Order
from .permissions import IsAdminOrOwner
from .utils import record_data, records_data



@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def customers_list_or_create(request):
    if request.method == "GET":
        return Response(records_data(Customer.objects.order_by("name")))
    d = request.data
    try:
        row = Customer.objects.create(customer_code=d.get("customer_code"), name=d.get("name"), phone=d.get("phone") or None,
            address=d.get("address") or None, user_id=d.get("user_id") or None)
    except IntegrityError:
        return Response({"message": "این کد مشتری قبلاً ثبت شده است."}, status=400)
    return Response({"id": row.pk, "message": "مشتری اضافه شد."}, status=201)


@api_view(["GET", "PUT", "DELETE"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def customer_detail(request, customer_id):
    customer = Customer.objects.filter(pk=customer_id).first()
    if not customer:
        return Response({"message": "مشتری یافت نشد."}, status=404)
    if request.method == "GET":
        invoices = customer.invoices.order_by("-date")
        payments = customer.payments.order_by("-date")
        total_purchases = invoices.aggregate(total=Sum("total_amount"))["total"] or 0
        total_paid = payments.aggregate(total=Sum("amount"))["total"] or 0
        return Response({
            "customer": record_data(customer),
            "orders": records_data(customer.orders.order_by("-order_date")),
            "invoices": records_data(invoices),
            "payments": records_data(payments),
            "financial": {
                "total_purchases": total_purchases,
                "total_paid": total_paid,
                "balance": total_purchases - total_paid,
            },
        })
    if request.method == "PUT":
        for field in ("customer_code", "name", "phone", "address"):
            if field in request.data:
                setattr(customer, field, request.data[field] or None)
        try:
            customer.save()
        except IntegrityError:
            return Response({"message": "این کد مشتری قبلاً ثبت شده است."}, status=400)
        return Response({"message": "مشتری بروزرسانی شد."})
    with transaction.atomic():
        customer.payments.all().delete()
        customer.invoices.all().delete()
        customer.orders.all().delete()
        customer.delete()
    return Response({"message": "مشتری حذف شد."})


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def customer_payment(request):
    d = request.data
    row = CustomerPayment.objects.create(customer_id=d.get("customer_id"), invoice_id=d.get("invoice_id") or None,
        amount=d.get("amount"), date=d.get("date") or date.today(), note=d.get("note") or None)
    return Response({"id": row.pk, "message": "پرداخت ثبت شد."}, status=201)


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def customer_usage(request, customer_id):
    counts = {"سفارش": Order.objects.filter(customer_id=customer_id).count(),
              "فاکتور": Invoice.objects.filter(customer_id=customer_id).count(),
              "پرداخت": CustomerPayment.objects.filter(customer_id=customer_id).count()}
    return Response({"hasHistory": sum(counts.values()) > 0, "counts": counts})
