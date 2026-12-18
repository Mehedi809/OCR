from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .models import Medicine


class MedicineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Medicine
        fields = ["id", "brand", "generic", "company", "strength", "form", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]
        extra_kwargs = {f: {"trim_whitespace": True} for f in ("brand", "generic", "company", "strength", "form")}

    def validate_brand(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Brand name is required.")
        return value

    def validate(self, attrs):
        # Same brand + company + strength (ignoring upper/lower case) would be a duplicate row.
        get = lambda f: attrs.get(f, getattr(self.instance, f, "") if self.instance else "")  # noqa: E731
        dup = Medicine.objects.filter(
            brand__iexact=get("brand"), company__iexact=get("company"), strength__iexact=get("strength")
        )
        if self.instance:
            dup = dup.exclude(pk=self.instance.pk)
        if dup.exists():
            raise serializers.ValidationError("This brand with the same company and strength already exists.")
        return attrs


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False)

    def validate(self, attrs):
        user = authenticate(username=attrs["username"], password=attrs["password"])
        if not user or not user.is_active or not user.is_staff:
            raise serializers.ValidationError("Wrong username or password.")
        attrs["user"] = user
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(trim_whitespace=False)
    new_password = serializers.CharField(trim_whitespace=False)

    def validate_old_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Current password is wrong.")
        return value

    def validate_new_password(self, value):
        validate_password(value, self.context["request"].user)
        return value
