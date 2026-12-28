from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import AppUser, Customer, Worker
from .permissions import IsAdminOrOwner
from .utils import bool_value, record_data


def user_can_manage(user, role):
    return user.role == "owner" or role in {"staff", "customer"}


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def users_list(request):
    rows = AppUser.objects.order_by("-created_at")
    result = []
    for row in rows:
        item = record_data(row)
        item.pop("password_hash", None)
        result.append(item)
    return Response(result)


@api_view(["PATCH"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def user_approve(request, user_id):
    user = AppUser.objects.filter(pk=user_id).first()
    if not user:
        return Response({"message": "کاربر یافت نشد."}, status=404)
    if not user_can_manage(request.user, user.role):
        return Response({"message": "شما اجازه‌ی تغییر این کاربر را ندارید."}, status=403)
    approved = bool_value(request.data.get("is_approved"))
    user.is_approved = approved
    user.save(update_fields=["is_approved"])
    created = False
    if approved and user.role == "customer" and not Customer.objects.filter(user=user).exists():
        code = f"WEB-{user.pk}"
        if Customer.objects.filter(customer_code=code).exists():
            code = f"{code}-{user.pk}"
        Customer.objects.create(customer_code=code, name=user.name, user=user)
        created = True
    if not approved:
        message = "تأیید کاربر لغو شد."
    elif created:
        message = "کاربر تأیید شد و پرونده‌ی مشتری برایش ساخته شد."
    else:
        message = "کاربر تأیید شد."
    return Response({"message": message})


@api_view(["PATCH", "DELETE"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def user_detail(request, user_id):
    target = AppUser.objects.filter(pk=user_id).first()
    if not target:
        return Response({"message": "کاربر یافت نشد."}, status=404)
    if request.method == "DELETE":
        if target.pk == request.user.pk:
            return Response({"message": "نمی‌توانید حساب خودتان را حذف کنید."}, status=400)
        if target.role == "owner" or not user_can_manage(request.user, target.role):
            status = 400 if target.role == "owner" else 403
            return Response({"message": "شما اجازه‌ی حذف این کاربر را ندارید."}, status=status)
        with transaction.atomic():
            Customer.objects.filter(user=target).update(user=None)
            Worker.objects.filter(user=target).update(user=None)
            target.delete()
        return Response({"message": "کاربر حذف شد."})
    data = request.data
    if not user_can_manage(request.user, target.role):
        return Response({"message": "شما اجازه‌ی تغییر این کاربر را ندارید."}, status=403)
    role = data.get("role")
    active = bool_value(data.get("is_active")) if "is_active" in data else None
    if target.role == "owner" and (role or active is False):
        return Response({"message": "نقش و فعال‌بودن حساب مالک قابل تغییر نیست."}, status=400)
    if role:
        if role not in {"admin", "staff", "customer"}:
            return Response({"message": "نقش نامعتبر است."}, status=400)
        if role == "admin" and request.user.role != "owner":
            return Response({"message": "فقط مالک می‌تواند ادمین تعیین کند."}, status=403)
        target.role = role
    if active is not None:
        target.is_active = active
    if "custom_permissions" in data:
        target.custom_permissions = data.get("custom_permissions")
    if not any(key in data for key in ("role", "is_active", "custom_permissions")):
        return Response({"message": "هیچ فیلدی برای بروزرسانی ارسال نشد."}, status=400)
    target.save()
    return Response({"message": "کاربر بروزرسانی شد."})


@api_view(["PATCH"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def user_link_customer(request, user_id):
    user = AppUser.objects.filter(pk=user_id, role="customer").first()
    if not user:
        return Response({"message": "کاربر مشتری یافت نشد."}, status=404)
    customer_id = request.data.get("customer_id")
    if customer_id:
        customer = Customer.objects.filter(pk=customer_id).first()
        if not customer:
            return Response({"message": "پرونده مشتری یافت نشد."}, status=404)
        if customer.user_id and customer.user_id != user.pk:
            return Response({"message": "این پرونده قبلاً به حساب دیگری وصل شده است."}, status=400)
        with transaction.atomic():
            Customer.objects.filter(user=user).exclude(pk=customer.pk).update(user=None)
            customer.user = user
            customer.save(update_fields=["user"])
    else:
        Customer.objects.filter(user=user).update(user=None)
    return Response({"message": "اتصال حساب کاربر بروزرسانی شد."})


@api_view(["PATCH"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def user_link_worker(request, user_id):
    user = AppUser.objects.filter(pk=user_id, role="staff").first()
    if not user:
        return Response({"message": "کاربر کارگر یافت نشد."}, status=404)
    worker_id = request.data.get("worker_id")
    worker = Worker.objects.filter(pk=worker_id).first() if worker_id else None
    if worker_id and not worker:
        return Response({"message": "پرونده‌ی کارگر یافت نشد."}, status=404)
    if worker and worker.user_id and worker.user_id != user.pk:
        return Response({"message": "این پرونده قبلاً به حساب دیگری وصل شده است."}, status=400)
    with transaction.atomic():
        Worker.objects.filter(user=user).update(user=None)
        if worker:
            worker.user = user
            worker.save(update_fields=["user"])
    return Response({"message": "اتصال حساب کارگر بروزرسانی شد."})
