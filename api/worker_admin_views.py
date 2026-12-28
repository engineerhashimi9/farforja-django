from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import (
    Worker, WorkerActivity, WorkerAdvance, WorkerAttendance, WorkerContractJob, WorkerPayment,
)
from .permissions import IsAdminOrOwner
from .utils import record_data, records_data



@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def workers_list_or_create(request):
    if request.method == "GET":
        return Response(records_data(Worker.objects.order_by("full_name")))
    d = request.data
    try:
        row = Worker.objects.create(
            worker_code=d.get("worker_code"),
            full_name=d.get("full_name"),
            phone=d.get("phone") or None,
            address=d.get("address") or None,
            start_date=d.get("start_date") or None,
            status=d.get("status") or "active",
            work_type=d.get("work_type") or "daily",
            hourly_rate=d.get("hourly_rate") or 0,
            daily_rate=d.get("daily_rate") or 0,
            day_hours=d.get("day_hours") or 8,
        )
    except IntegrityError:
        return Response({"message": "این کد کارگر قبلاً ثبت شده است."}, status=400)
    return Response({"id": row.pk, "message": "کارگر اضافه شد."}, status=201)


@api_view(["GET", "PUT", "DELETE"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def worker_detail(request, worker_id):
    worker = Worker.objects.filter(pk=worker_id).first()
    if not worker:
        return Response({"message": "کارگر یافت نشد."}, status=404)
    if request.method == "GET":
        return Response(record_data(worker))
    if request.method == "PUT":
        for field in ("full_name", "phone", "address", "status", "work_type", "hourly_rate", "daily_rate", "day_hours"):
            if field in request.data:
                value = request.data[field]
                if field in {"hourly_rate", "daily_rate", "day_hours"} and value in (None, ""):
                    value = 8 if field == "day_hours" else 0
                setattr(worker, field, value)
        worker.save()
        return Response({"message": "کارگر بروزرسانی شد."})
    with transaction.atomic():
        WorkerContractJob.objects.filter(worker=worker).delete()
        WorkerAttendance.objects.filter(worker=worker).delete()
        WorkerActivity.objects.filter(worker=worker).delete()
        WorkerPayment.objects.filter(worker=worker).delete()
        WorkerAdvance.objects.filter(worker=worker).delete()
        worker.delete()
    return Response({"message": "کارگر حذف شد."})


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def worker_attendance_save(request):
    d = request.data
    row, _ = WorkerAttendance.objects.update_or_create(worker_id=d.get("worker_id"), date=d.get("date"), defaults={
        "status": d.get("status") or "present", "hours_worked": d.get("hours_worked") or 0, "note": d.get("note") or None})
    return Response({"id": row.pk, "message": "حضور و غیاب ثبت شد."})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def worker_attendance_list(request, worker_id):
    rows = WorkerAttendance.objects.filter(worker_id=worker_id)
    if request.query_params.get("from"):
        rows = rows.filter(date__gte=request.query_params["from"])
    if request.query_params.get("to"):
        rows = rows.filter(date__lte=request.query_params["to"])
    return Response(records_data(rows.order_by("-date")))


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def worker_advance(request):
    d = request.data
    try:
        amount = Decimal(str(d.get("amount")))
    except (InvalidOperation, TypeError, ValueError):
        return Response({"message": "مبلغ باید بیشتر از صفر باشد."}, status=400)
    if not amount.is_finite() or amount <= 0:
        return Response({"message": "مبلغ باید بیشتر از صفر باشد."}, status=400)
    row = WorkerAdvance.objects.create(worker_id=d.get("worker_id"), amount=amount, date=d.get("date") or date.today(),
        note=d.get("note") or None, kind="payment" if d.get("kind") == "payment" else "advance")
    return Response({"id": row.pk, "message": "پرداخت ثبت شد."}, status=201)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def worker_payment(request):
    d = request.data
    row = WorkerPayment.objects.create(worker_id=d.get("worker_id"), period_start=d.get("period_start"), period_end=d.get("period_end"),
        total_hours=d.get("total_hours") or 0, total_salary=d.get("total_salary") or 0, advance_paid=d.get("advance_paid") or 0,
        lunch_cost=d.get("lunch_cost") or 0, debt=d.get("debt") or 0, net_payable=d.get("net_payable") or 0, note=d.get("note") or None)
    return Response({"id": row.pk, "message": "حقوق ثبت شد."}, status=201)


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def worker_report(request, worker_id):
    worker = Worker.objects.filter(pk=worker_id).first()
    if not worker:
        return Response({"message": "کارگر یافت نشد."}, status=404)
    start, end = request.query_params.get("from", "2000-01-01"), request.query_params.get("to", "2100-01-01")
    attendance = WorkerAttendance.objects.filter(worker=worker, date__range=(start, end)).order_by("-date")
    advances = WorkerAdvance.objects.filter(worker=worker, date__range=(start, end)).order_by("-date")
    payments = WorkerPayment.objects.filter(worker=worker, period_start__gte=start, period_end__lte=end).order_by("-period_start")
    summary = attendance.aggregate(total_days=Count("id"), present_days=Count("id", filter=Q(status="present")),
                                   absent_days=Count("id", filter=Q(status="absent")), total_hours=Sum("hours_worked"))
    return Response({"worker": record_data(worker), "attendance_summary": summary, "attendance_list": records_data(attendance),
                     "advances_list": records_data(advances), "payments_list": records_data(payments),
                     "total_advances": sum((x.amount for x in advances), Decimal("0"))})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def worker_usage(request, worker_id):
    counts = {"حضور": WorkerAttendance.objects.filter(worker_id=worker_id).count(), "فعالیت": WorkerActivity.objects.filter(worker_id=worker_id).count(),
              "حقوق": WorkerPayment.objects.filter(worker_id=worker_id).count(), "مساعده": WorkerAdvance.objects.filter(worker_id=worker_id).count()}
    return Response({"hasHistory": sum(counts.values()) > 0, "counts": counts})
