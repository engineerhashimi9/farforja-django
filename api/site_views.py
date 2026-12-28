from pathlib import Path
import time
from urllib.parse import quote

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .media_utils import save_optimized_image
from .models import AppUser, HeroImage, Note, NoteFile, NoteShare, Notification, Setting
from .permissions import IsAdminOrOwner, IsWorkerOrAbove
from .utils import records_data

MAX_NOTE_FILE = 5 * 1024 * 1024
BLOCKED_EXTENSIONS = {"exe", "bat", "cmd", "com", "msi", "sh", "js", "vbs", "ps1", "scr", "jar", "php", "dll", "apk"}


@api_view(["GET", "POST"])
@permission_classes([AllowAny])
def hero_collection(request):
    if request.method == "POST":
        if not getattr(request.user, "is_authenticated", False) or request.user.role not in {"owner", "admin"}:
            return Response({"message": "شما دسترسی به این بخش را ندارید."}, status=403)
        image = request.FILES.get("image")
        if not image:
            return Response({"message": "هیچ عکسی ارسال نشد."}, status=400)
        if image.size > 20 * 1024 * 1024:
            return Response({"message": "حجم تصویر بیش از حد مجاز است."}, status=400)
        path = save_optimized_image(image, "hero", f"{time.time_ns()}.jpg", (1600, 1600))
        row = HeroImage.objects.create(image_path=path)
        return Response({"id": row.pk, "image_path": path}, status=201)
    return Response(records_data(HeroImage.objects.order_by("sort_order", "created_at")))


@api_view(["DELETE"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def hero_delete(request, hero_id):
    row = HeroImage.objects.filter(pk=hero_id).first()
    if not row:
        return Response({"message": "عکس یافت نشد."}, status=404)
    path = Path(settings.MEDIA_ROOT) / row.image_path.removeprefix("/uploads/")
    row.delete()
    path.unlink(missing_ok=True)
    return Response({"message": "عکس حذف شد."})


@api_view(["GET"])
@permission_classes([AllowAny])
def site_settings(request):
    rows = {item.setting_key: item.setting_value for item in Setting.objects.filter(setting_key__in=["logo_path", "logo_updated_at"])}
    return Response({"logo_path": rows.get("logo_path"), "logo_updated_at": rows.get("logo_updated_at")})


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def site_logo(request):
    image = request.FILES.get("logo")
    if not image:
        return Response({"message": "هیچ عکسی ارسال نشد."}, status=400)
    if image.size > 8 * 1024 * 1024:
        return Response({"message": "حجم تصویر بیش از حد مجاز است."}, status=400)
    path = save_optimized_image(image, "site", "logo.png", (512, 512), mode="contain")
    now = str(time.time_ns() // 1_000_000)
    Setting.objects.update_or_create(setting_key="logo_path", defaults={"setting_value": path})
    Setting.objects.update_or_create(setting_key="logo_updated_at", defaults={"setting_value": now})
    return Response({"logo_path": path, "logo_updated_at": now})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def notifications_list(request):
    rows = Notification.objects.order_by("-id")[:20]
    return Response({"items": records_data(rows), "unread": Notification.objects.filter(is_read=False).count()})


@api_view(["PATCH"])
@permission_classes([IsAuthenticated, IsAdminOrOwner])
def notification_read(request, notification_id=None):
    query = Notification.objects.filter(is_read=False) if notification_id is None else Notification.objects.filter(pk=notification_id)
    query.update(is_read=True)
    return Response({"message": "ok"})


def note_access(note_id, user):
    note = Note.objects.filter(pk=note_id).first()
    if not note:
        return None, False
    if note.user_id == user.pk:
        return note, True
    if NoteShare.objects.filter(note=note, user=user).exists():
        return note, False
    return None, False


def default_title(user):
    title = "یادداشت شماره "
    max_num = 0
    for existing in Note.objects.filter(user=user, title__startswith=title).values_list("title", flat=True):
        value = existing.removeprefix(title)
        if value.isdigit():
            max_num = max(max_num, int(value))
    return f"{title}{max_num + 1}"


def sync_note_shares(note, ids, owner_id):
    clean = {int(value) for value in (ids or []) if str(value).isdigit() and int(value) != owner_id}
    eligible = set(AppUser.objects.filter(pk__in=clean, role__in=["admin", "owner", "staff"], is_approved=True, is_active=True).values_list("pk", flat=True))
    NoteShare.objects.filter(note=note).exclude(user_id__in=eligible).delete()
    for user_id in eligible:
        NoteShare.objects.get_or_create(note=note, user_id=user_id)


def display_name(file_row):
    original = file_row.original_name or ""
    extension = Path(original).suffix
    display = file_row.display_name
    if extension and not display.lower().endswith(extension.lower()):
        display += extension
    return {"id": file_row.pk, "display_name": file_row.display_name,
            "original_name": file_row.original_name, "mime_type": file_row.mime_type,
            "size": file_row.size, "download_name": display}


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsWorkerOrAbove])
def notes_received(request):
    shares = NoteShare.objects.filter(user=request.user).select_related("note", "note__user").order_by("-shared_at", "-id")
    return Response([{
        "id": share.note_id, "title": share.note.title, "updated_at": share.note.updated_at,
        "preview": (share.note.body or "")[:160], "from_name": share.note.user.name,
        "is_read": share.is_read, "shared_at": share.shared_at, "file_count": share.note.files.count(),
    } for share in shares])


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsWorkerOrAbove])
def notes_unread(request):
    return Response({"count": NoteShare.objects.filter(user=request.user, is_read=False).count()})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsWorkerOrAbove])
def notes_recipients(request):
    rows = AppUser.objects.filter(role__in=["admin", "owner", "staff"], is_approved=True, is_active=True).exclude(pk=request.user.pk).order_by("name")
    return Response([{"id": row.pk, "name": row.name} for row in rows])


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsWorkerOrAbove])
def note_collection(request):
    if request.method == "GET":
        rows = Note.objects.filter(user=request.user).order_by("-updated_at", "-id")
        return Response([{
            "id": note.pk,
            "title": note.title,
            "created_at": note.created_at,
            "updated_at": note.updated_at,
            "preview": (note.body or "")[:160],
            "file_count": note.files.count(),
            "share_count": note.shares.count(),
        } for note in rows])

    title = str(request.data.get("title") or "").strip() or default_title(request.user)
    note = Note.objects.create(user=request.user, title=title[:200], body=request.data.get("body") or None)
    sync_note_shares(note, request.data.get("share_with"), request.user.pk)
    return Response({"id": note.pk, "title": title}, status=201)


@api_view(["GET", "PUT", "DELETE"])
@permission_classes([IsAuthenticated, IsWorkerOrAbove])
def note_detail(request, note_id):
    note, mine = note_access(note_id, request.user)
    if not note:
        return Response({"message": "یادداشت پیدا نشد."}, status=404)
    if request.method == "GET":
        files = [display_name(row) for row in note.files.order_by("id")]
        data = {
            "note": {
                "id": note.pk,
                "title": note.title,
                "body": note.body or "",
                "created_at": note.created_at,
                "updated_at": note.updated_at,
                "mine": mine,
            },
            "files": files,
        }
        if mine:
            data["shared_with"] = [
                {"id": share.user_id, "name": share.user.name}
                for share in note.shares.select_related("user").order_by("user__name")
            ]
        else:
            data["note"]["owner_name"] = note.user.name
            NoteShare.objects.filter(note=note, user=request.user).update(is_read=True)
        return Response(data)

    if not mine:
        return Response({"message": "یادداشت پیدا نشد."}, status=404)
    if request.method == "DELETE":
        note.delete()
        return Response({"message": "یادداشت حذف شد."})
    title = str(request.data.get("title") or "").strip() or note.title
    note.title = title[:200]
    note.body = request.data.get("body") or None
    note.save()
    if "share_with" in request.data:
        sync_note_shares(note, request.data.get("share_with"), request.user.pk)
    return Response({"message": "یادداشت بروزرسانی شد."})


@api_view(["DELETE"])
@permission_classes([IsAuthenticated, IsWorkerOrAbove])
def note_leave(request, note_id):
    NoteShare.objects.filter(note_id=note_id, user=request.user).delete()
    return Response({"message": "یادداشت از فهرست شما حذف شد."})


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsWorkerOrAbove])
def note_files_add(request, note_id):
    note, mine = note_access(note_id, request.user)
    if not note or not mine:
        return Response({"message": "یادداشت پیدا نشد."}, status=404)
    files = request.FILES.getlist("files")
    if not files:
        return Response({"message": "فایلی انتخاب نشده است."}, status=400)
    if note.files.count() + len(files) > 20:
        return Response({"message": "حداکثر ۲۰ فایل برای هر یادداشت مجاز است."}, status=400)
    for uploaded in files:
        if uploaded.size > MAX_NOTE_FILE:
            return Response({"message": "حجم هر فایل حداکثر ۵ مگابایت است."}, status=400)
        suffix = Path(uploaded.name).suffix.lower().lstrip(".")
        if suffix in BLOCKED_EXTENSIONS:
            return Response({"message": "این نوع فایل مجاز نیست."}, status=400)

    used = set(note.files.values_list("display_name", flat=True))
    added = []
    with transaction.atomic():
        for uploaded in files:
            base = Path(uploaded.name).stem[:180] or "file"
            display = base
            counter = 2
            while display in used:
                display = f"{base} ({counter})"
                counter += 1
            used.add(display)
            content = uploaded.read()
            row = NoteFile.objects.create(
                note=note,
                display_name=display,
                original_name=uploaded.name,
                mime_type=uploaded.content_type,
                size=len(content),
                file_data=content,
            )
            added.append(display_name(row))
        Note.objects.filter(pk=note.pk).update(updated_at=timezone.now())
    return Response({"files": added}, status=201)


def accessible_file(file_id, user, owner_only=False):
    file_row = NoteFile.objects.filter(pk=file_id).select_related("note").first()
    if not file_row:
        return None
    note, mine = note_access(file_row.note_id, user)
    if not note or (owner_only and not mine):
        return None
    return file_row


@api_view(["PATCH", "DELETE"])
@permission_classes([IsAuthenticated, IsWorkerOrAbove])
def note_file_edit(request, file_id):
    row = accessible_file(file_id, request.user, owner_only=True)
    if not row:
        return Response({"message": "فایل پیدا نشد."}, status=404)
    if request.method == "DELETE":
        with transaction.atomic():
            note_id = row.note_id
            row.delete()
            Note.objects.filter(pk=note_id).update(updated_at=timezone.now())
        return Response({"message": "فایل حذف شد."})
    title = str(request.data.get("display_name") or "").strip()
    if not title:
        return Response({"message": "اسم فایل را بنویسید."}, status=400)
    row.display_name = title[:200]
    row.save(update_fields=["display_name"])
    return Response({"message": "اسم فایل عوض شد."})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsWorkerOrAbove])
def note_file_download(request, file_id):
    row = accessible_file(file_id, request.user)
    if not row:
        return Response({"message": "فایل پیدا نشد."}, status=404)
    filename = display_name(row)["download_name"]
    response = HttpResponse(bytes(row.file_data), content_type=row.mime_type or "application/octet-stream")
    response["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"
    response["X-Content-Type-Options"] = "nosniff"
    return response
