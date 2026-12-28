import math
from datetime import date
from decimal import Decimal

from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Product, Worker, WorkerAdvance, WorkerAttendance, WorkerContractJob
from .permissions import IsAdminOrOwner, IsWorker, IsWorkerOrAbove
from .utils import record_data, records_data, selected_fields

DAY_PARTS = {"full", "half", "hours", "absent"}


def number(value):
    try:
        result = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    return result if math.isfinite(result) else 0.0


def wage_for(worker, part, hours):
    if not part or part == "absent" or worker.work_type == "contract":
        return 0, 0
    day_hours = number(worker.day_hours) or 8
    daily, hourly = number(worker.daily_rate), number(worker.hourly_rate)
    full = daily if daily > 0 else hourly * day_hours
    if part == "full":
        return round(full, 2), day_hours
    if part == "half":
        return round(full / 2, 2), day_hours / 2
    worked = number(hours)
    wage = worked * hourly if hourly > 0 else (daily * worked / day_hours if daily > 0 else 0)
    return round(wage, 2), worked


def linked_worker(user):
    return Worker.objects.filter(user=user).first()


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsWorkerOrAbove])
def worker_products(request):
    products = Product.objects.filter(is_active=True).select_related("category").order_by("name")
    return Response([{"id": p.pk, "product_code": p.product_code, "name": p.name,
                      "category_name": p.category.name if p.category_id else None,
                      "weight": p.weight, "image_path": p.image_path} for p in products])


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsWorker])
def my_worker_panel(request):
    worker = linked_worker(request.user)
    if not worker:
        return Response({"message": "حساب شما هنوز به پرونده‌ی کارگری وصل نشده. لطفاً به مدیر کارخانه بگویید این کار را انجام دهد."}, status=404)
    attendance = list(WorkerAttendance.objects.filter(worker=worker).order_by("-date")[:60])
    advances = list(WorkerAdvance.objects.filter(worker=worker).order_by("-date")[:60])
    payments = list(worker.payments.order_by("-period_start")[:24])
    worker_fields = (
        "id", "worker_code", "full_name", "phone", "start_date", "status",
        "work_type", "hourly_rate", "daily_rate",
    )
    payment_fields = (
        "period_start", "period_end", "total_hours", "total_salary", "advance_paid",
        "lunch_cost", "debt", "net_payable", "note",
    )
    return Response({
        "worker": selected_fields(worker, worker_fields),
        "attendance": [
            {"date": row.date, "status": row.status, "hours_worked": row.hours_worked, "note": row.note}
            for row in attendance
        ],
        "advances": [
            {"amount": row.amount, "date": row.date, "note": row.note}
            for row in advances
        ],
        "payments": [selected_fields(payment, payment_fields) for payment in payments],
        "summary": {
            "present_days": sum(row.status == "present" for row in attendance),
            "absent_days": sum(row.status == "absent" for row in attendance),
            "total_hours": sum((row.hours_worked for row in attendance), Decimal("0")),
            "total_advances": sum((row.amount for row in advances), Decimal("0")),
            "total_paid": sum((row.net_payable for row in payments), Decimal("0")),
        },
    })


def ledger_for(worker, start, end):
    earned_before = sum((x.wage_amount for x in WorkerAttendance.objects.filter(worker=worker, date__lt=start)), Decimal("0"))
    earned_before += sum((x.amount for x in WorkerContractJob.objects.filter(worker=worker, work_date__lt=start)), Decimal("0"))
    given_before = sum((x.amount for x in WorkerAdvance.objects.filter(worker=worker, date__lt=start)), Decimal("0"))
    attendance = WorkerAttendance.objects.filter(worker=worker, date__range=(start, end)).order_by("date")
    jobs = WorkerContractJob.objects.filter(worker=worker, work_date__range=(start, end)).order_by("work_date", "id")
    payments = WorkerAdvance.objects.filter(worker=worker, date__range=(start, end)).order_by("date", "id")
    days = {}
    def day(key):
        return days.setdefault(key.isoformat(), {"date": key.isoformat(), "day_part": None, "status": None, "hours_worked": 0,
            "wage_amount": 0, "note": None, "jobs": [], "contract_amount": 0})
    for row in attendance:
        entry = day(row.date)
        entry.update({"day_part": row.day_part, "status": row.status, "hours_worked": row.hours_worked, "wage_amount": row.wage_amount, "note": row.note})
    for row in jobs:
        entry = day(row.work_date)
        entry["jobs"].append({"job_type": row.job_type, "job_label": row.job_label, "quantity": row.quantity,
            "unit": row.unit, "unit_label": row.unit_label, "unit_price": row.unit_price, "amount": row.amount})
        entry["contract_amount"] += row.amount
    entries = sorted(days.values(), key=lambda x: x["date"])
    for entry in entries:
        entry["total"] = round(float(entry["wage_amount"] + entry["contract_amount"]), 2)
    earned = sum((Decimal(str(x["total"])) for x in entries), Decimal("0"))
    given = sum((x.amount for x in payments), Decimal("0"))
    opening = earned_before - given_before
    return {"worker": record_data(worker), "from": start, "to": end, "opening_balance": opening, "days": entries,
        "payments": records_data(payments), "totals": {"earned": earned, "given": given, "closing_balance": opening + earned - given}}


def date_range(request):
    start, end = request.query_params.get("from"), request.query_params.get("to")
    try:
        return date.fromisoformat(start), date.fromisoformat(end)
    except (TypeError, ValueError):
        return None


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsWorker])
def my_worker_ledger(request):
    selected = date_range(request)
    if not selected:
        return Response({"message": "بازه‌ی تاریخ نامعتبر است."}, status=400)
    worker = linked_worker(request.user)
    if not worker:
        return Response({"message": "حساب شما هنوز به پرونده‌ی کارگری وصل نشده."}, status=404)
    return Response(ledger_for(worker, *selected))


@api_view(["GET", "DELETE"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def worker_day(request, worker_id):
    worker = Worker.objects.filter(pk=worker_id).first()
    if not worker:
        return Response({"message": "کارگر یافت نشد."}, status=404)
    if request.method == "DELETE":
        try:
            selected_date = date.fromisoformat(request.query_params.get("date", ""))
        except ValueError:
            return Response({"message": "تاریخ لازم است."}, status=400)
        WorkerAttendance.objects.filter(worker=worker, date=selected_date).delete()
        WorkerContractJob.objects.filter(worker=worker, work_date=selected_date).delete()
        return Response({"message": "ثبت آن روز حذف شد."})
    try:
        selected_date = date.fromisoformat(request.query_params.get("date", ""))
    except (TypeError, ValueError):
        return Response({"message": "تاریخ لازم است."}, status=400)
    attendance = WorkerAttendance.objects.filter(worker=worker, date=selected_date).first()
    jobs = WorkerContractJob.objects.filter(worker=worker, work_date=selected_date).order_by("id")
    return Response({"attendance": record_data(attendance) if attendance else None, "jobs": records_data(jobs)})


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def worker_day_entry(request):
    worker_id = request.data.get("worker_id")
    if not worker_id:
        return Response({"message": "کارگر و تاریخ لازم است."}, status=400)
    worker = Worker.objects.filter(pk=worker_id).first()
    if not worker:
        return Response({"message": "کارگر یافت نشد."}, status=404)
    return save_worker_day(request, worker)


def save_worker_day(request, worker):
    d = request.data
    part = d.get("day_part")
    if part and part not in DAY_PARTS:
        return Response({"message": "نوع روز نامعتبر است."}, status=400)
    try:
        selected_date = date.fromisoformat(d.get("date", ""))
    except (TypeError, ValueError):
        return Response({"message": "کارگر و تاریخ لازم است."}, status=400)
    jobs = d.get("jobs") if isinstance(d.get("jobs"), list) else []
    clean = []
    for job in jobs:
        if not isinstance(job, dict):
            continue
        if not job.get("job_type"):
            continue
        quantity, unit_price = number(job.get("quantity")), number(job.get("unit_price"))
        if quantity <= 0 or unit_price < 0:
            return Response({"message": "مقدار و قیمت کار کانتورات معتبر نیست."}, status=400)
        clean.append({"job_type": str(job["job_type"])[:50], "job_label": str(job.get("job_label") or "")[:100] or None,
            "quantity": quantity, "unit": str(job.get("unit") or "kg")[:20], "unit_label": str(job.get("unit_label") or "")[:50] or None,
            "unit_price": unit_price, "amount": round(quantity * unit_price, 2), "note": str(job.get("note") or "")[:255] or None})
    with transaction.atomic():
        attendance = WorkerAttendance.objects.filter(worker=worker, date=selected_date).first()
        if part:
            wage, hours = wage_for(worker, part, d.get("hours"))
            defaults = {"status": "absent" if part == "absent" else "present", "day_part": part,
                        "hours_worked": hours, "wage_amount": wage, "note": d.get("note") or None}
            if attendance:
                for key, val in defaults.items(): setattr(attendance, key, val)
                attendance.save()
            else:
                WorkerAttendance.objects.create(worker=worker, date=selected_date, **defaults)
        elif attendance:
            attendance.note = d.get("note") or None
            attendance.save(update_fields=["note"])
        elif d.get("note") and not clean:
            WorkerAttendance.objects.create(worker=worker, date=selected_date, status="present", note=d["note"])
        WorkerContractJob.objects.filter(worker=worker, work_date=selected_date).delete()
        for job in clean:
            WorkerContractJob.objects.create(worker=worker, work_date=selected_date, **job)
    return Response({"message": "کار روز ثبت شد."})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def worker_ledger(request, worker_id):
    selected = date_range(request)
    if not selected:
        return Response({"message": "بازه‌ی تاریخ نامعتبر است."}, status=400)
    worker = Worker.objects.filter(pk=worker_id).first()
    if not worker:
        return Response({"message": "کارگر یافت نشد."}, status=404)
    return Response(ledger_for(worker, *selected))


@api_view(["DELETE"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def worker_payment_delete(request, worker_id, payment_id):
    WorkerAdvance.objects.filter(pk=payment_id, worker_id=worker_id).delete()
    return Response({"message": "حذف شد."})
