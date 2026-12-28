import calendar
from datetime import date
from decimal import Decimal

from django.db.models import Sum
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import FactoryExpense, HomeExpense, IncomeRecord
from .permissions import IsAdminOrOwner
from .utils import record_data, records_data


def filter_dates(queryset, request, date_field="date"):
    start, end, kind = request.query_params.get("from"), request.query_params.get("to"), request.query_params.get("type")
    if start:
        queryset = queryset.filter(**{f"{date_field}__gte": start})
    if end:
        queryset = queryset.filter(**{f"{date_field}__lte": end})
    if kind:
        queryset = queryset.filter(type=kind)
    return queryset


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def income_list_or_create(request):
    if request.method == "GET":
        rows = filter_dates(IncomeRecord.objects.select_related("customer", "invoice"), request, "date").order_by("-date")
        result = []
        for row in rows:
            item = record_data(row)
            item["customer_name"] = row.customer.name if row.customer_id else None
            item["bill_number"] = row.invoice.bill_number if row.invoice_id else None
            result.append(item)
        return Response(result)
    data = request.data
    row = IncomeRecord.objects.create(
        type=data.get("type"), invoice_id=data.get("invoice_id") or None,
        customer_id=data.get("customer_id") or None, amount=data.get("amount"),
        date=data.get("date") or date.today(), description=data.get("description") or None,
    )
    return Response({"id": row.pk, "message": "درآمد ثبت شد."}, status=201)


@api_view(["DELETE"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def income_delete(request, row_id):
    IncomeRecord.objects.filter(pk=row_id).delete()
    return Response({"message": "درآمد حذف شد."})

def expense_views(model, request):
    if request.method == "GET":
        rows = filter_dates(model.objects.all(), request).order_by("-date")
        return Response(records_data(rows))
    data = request.data
    row = model.objects.create(type=data.get("type"), amount=data.get("amount"), date=data.get("date") or date.today(), description=data.get("description") or None)
    return Response({"id": row.pk, "message": "مصرف ثبت شد."}, status=201)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def factory_expenses(request):
    return expense_views(FactoryExpense, request)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def home_expenses(request):
    return expense_views(HomeExpense, request)


@api_view(["DELETE"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def factory_expense_delete(request, row_id):
    FactoryExpense.objects.filter(pk=row_id).delete()
    return Response({"message": "مصرف حذف شد."})


@api_view(["DELETE"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def home_expense_delete(request, row_id):
    HomeExpense.objects.filter(pk=row_id).delete()
    return Response({"message": "مصرف حذف شد."})

def total_between(model, start, end):
    return model.objects.filter(date__range=(start, end)).aggregate(total=Sum("amount"))["total"] or Decimal("0")

def by_type(model, start, end):
    return list(model.objects.filter(date__range=(start, end)).values("type").annotate(total=Sum("amount")).order_by("type"))


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def finance_dashboard(request):
    start = request.query_params.get("from")
    end = request.query_params.get("to")
    if not start or not end:
        year, month = request.query_params.get("year"), request.query_params.get("month")
        if not year or not month:
            today = date.today()
            year, month = str(today.year), f"{today.month:02d}"
        month_number = int(month)
        last_day = calendar.monthrange(int(year), month_number)[1]
        month_start = f"{int(year):04d}-{month_number:02d}-01"
        month_end = f"{int(year):04d}-{month_number:02d}-{last_day:02d}"
        start = start or month_start
        end = end or month_end
    income = total_between(IncomeRecord, start, end)
    factory = total_between(FactoryExpense, start, end)
    home = total_between(HomeExpense, start, end)
    return Response({
        "month": request.query_params.get("month"), "year": request.query_params.get("year"),
        "total_income": income, "total_factory_expenses": factory,
        "total_home_expenses": home, "total_expenses": factory + home,
        "net_profit": income - factory - home,
        "income_by_type": by_type(IncomeRecord, start, end),
        "factory_by_type": by_type(FactoryExpense, start, end),
        "home_by_type": by_type(HomeExpense, start, end),
    })
