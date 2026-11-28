from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from accounts.models import Membership, Organization, Role, User


class LoginSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)


class PasswordResetSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer[Any]):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(trim_whitespace=False)


class OrganizationRefSerializer(serializers.ModelSerializer[Organization]):
    class Meta:
        model = Organization
        fields = ["id", "name"]


class MembershipSerializer(serializers.ModelSerializer[Membership]):
    organization = OrganizationRefSerializer()
    role = serializers.ChoiceField(Role.choices)

    class Meta:
        model = Membership
        fields = ["organization", "role"]


class MeSerializer(serializers.ModelSerializer[User]):
    memberships = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "memberships"]

    @extend_schema_field(MembershipSerializer(many=True))
    def get_memberships(self, user: User) -> list[dict[str, Any]]:
        qs = user.memberships.select_related("organization").order_by("organization__name")
        return MembershipSerializer(qs, many=True).data  # type: ignore[return-value]


class InviteTokenSerializer(serializers.Serializer[Any]):
    token = serializers.CharField()


class InviteAcceptSerializer(InviteTokenSerializer):
    email = serializers.EmailField(required=False)
    password = serializers.CharField(required=False, trim_whitespace=False)
    organization_name = serializers.CharField(required=False, max_length=120)


class InviteLookupResponseSerializer(serializers.Serializer[Any]):
    organization_name = serializers.CharField(allow_null=True)
    role = serializers.ChoiceField(Role.choices)


class InviteCreateSerializer(serializers.Serializer[Any]):
    role = serializers.ChoiceField(Role.choices)


class InviteCreatedSerializer(serializers.Serializer[Any]):
    url = serializers.CharField()
    expires_at = serializers.DateTimeField()
