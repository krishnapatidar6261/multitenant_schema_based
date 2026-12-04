from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework.authtoken.models import Token

from .models import Client, Domain, UserTenant

User = get_user_model()


class RegisterSerializer(serializers.Serializer):
    tenant_name = serializers.CharField(max_length=120)
    tenant_slug = serializers.RegexField(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=50)
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(
        write_only=True, min_length=8, trim_whitespace=False
    )

    def validate_tenant_name(self, value):
        if Client.objects.filter(name__iexact=value).exists():
            raise serializers.ValidationError("A tenant with this name already exists.")
        return value

    def validate_tenant_slug(self, value):
        schema = value.replace("-", "_")
        if (
            Client.objects.filter(schema_name=schema).exists()
            or Domain.objects.filter(domain=f"{value}.localhost").exists()
        ):
            raise serializers.ValidationError("This tenant slug is already in use.")
        return value

    def validate_username(self, value):
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("This username is already in use.")
        return value

    @transaction.atomic
    def create(self, data):
        try:
            slug = data["tenant_slug"]
            tenant = Client.objects.create(
                schema_name=slug.replace("-", "_"), name=data["tenant_name"]
            )
            Domain.objects.create(
                domain=f"{slug}.localhost", tenant=tenant, is_primary=True
            )
            user = User.objects.create_user(
                username=data["username"], password=data["password"]
            )
            UserTenant.objects.create(user=user, tenant=tenant, is_admin=True)
            token, _ = Token.objects.get_or_create(user=user)
            return {"tenant": tenant, "user": user, "token": token.key}
        except IntegrityError as exc:
            raise serializers.ValidationError(
                "Tenant, domain, or username already exists."
            ) from exc

    def to_representation(self, obj):
        return {
            "tenant": {
                "id": obj["tenant"].pk,
                "name": obj["tenant"].name,
                "schema": obj["tenant"].schema_name,
                "domain": obj["tenant"].domains.get(is_primary=True).domain,
            },
            "username": obj["user"].username,
            "token": obj["token"],
        }
