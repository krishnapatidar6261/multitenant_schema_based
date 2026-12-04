from django.contrib.auth import authenticate
from django.db import connection
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import UserTenant
from .serializers import RegisterSerializer


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if connection.schema_name != "public":
            return Response(
                {"detail": "Register tenants through the public hostname."}, status=400
            )
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        username, password = request.data.get("username"), request.data.get("password")
        user = (
            authenticate(request, username=username, password=password)
            if isinstance(username, str) and isinstance(password, str)
            else None
        )
        if user is None:
            return Response({"detail": "Invalid credentials."}, status=400)
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key})


class TenantMembershipPermission(IsAuthenticated):
    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        tenant = getattr(connection, "tenant", None)
        if tenant is None or tenant.schema_name == "public":
            raise PermissionDenied("A tenant hostname is required.")
        if not UserTenant.objects.filter(user=request.user, tenant=tenant).exists():
            raise PermissionDenied("User is not a member of this tenant.")
        return True
