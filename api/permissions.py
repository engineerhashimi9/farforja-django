from rest_framework.permissions import BasePermission


class RolePermission(BasePermission):
    allowed_roles = ()

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role in self.allowed_roles)


class IsAdminOrOwner(RolePermission):
    allowed_roles = ("owner", "admin")


class IsWorkerOrAbove(RolePermission):
    allowed_roles = ("owner", "admin", "staff")


class IsCustomer(RolePermission):
    allowed_roles = ("customer",)


class IsWorker(RolePermission):
    allowed_roles = ("staff",)
