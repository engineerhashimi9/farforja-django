import bcrypt
from django.db import IntegrityError
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .authentication import issue_token
from .models import AppUser
from .utils import record_data


@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):
    email, password = request.data.get("email"), request.data.get("password")
    if not email or not password:
        return Response({"message": "ایمیل و رمز عبور الزامی است."}, status=400)
    user = AppUser.objects.filter(email=email, is_active=True).first()
    if not user:
        return Response({"message": "ایمیل یا رمز عبور اشتباه است."}, status=401)
    if not user.is_approved:
        return Response({"message": "حساب شما هنوز تأیید نشده. لطفاً منتظر تأیید ادمین باشید."}, status=403)
    try:
        valid = bcrypt.checkpw(password.encode(), user.password_hash.encode())
    except (ValueError, TypeError):
        valid = False
    if not valid:
        return Response({"message": "ایمیل یا رمز عبور اشتباه است."}, status=401)
    return Response({"token": issue_token(user), "user": {"id": user.pk, "name": user.name, "email": user.email, "role": user.role}})


@api_view(["POST"])
@permission_classes([AllowAny])
def register(request):
    name, email, password = request.data.get("name"), request.data.get("email"), request.data.get("password")
    if not name or not email or not password:
        return Response({"message": "نام، ایمیل و رمز عبور الزامی است."}, status=400)
    role = request.data.get("role") if request.data.get("role") in {"staff", "customer"} else "customer"
    try:
        AppUser.objects.create(name=name, email=email.lower().strip(), password_hash=bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=10)).decode(), role=role, is_approved=False)
    except IntegrityError:
        return Response({"message": "این ایمیل قبلاً ثبت شده است."}, status=409)
    return Response({"message": "ثبت‌نام موفق. منتظر تأیید ادمین باشید."}, status=201)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_me(request):
    user = AppUser.objects.filter(pk=request.user.pk).first()
    if not user:
        return Response({"message": "کاربر یافت نشد."}, status=404)
    data = record_data(user)
    data.pop("password_hash", None)
    return Response(data)
