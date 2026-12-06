from typing import Any

from rest_framework import serializers


class AlertSettingSerializer(serializers.Serializer[dict[str, Any]]):
    recipients = serializers.ListField(child=serializers.EmailField(), max_length=50)
    notify_at_risk = serializers.BooleanField()
    notify_breached = serializers.BooleanField()

    def validate_recipients(self, value: list[str]) -> list[str]:
        emails = list(dict.fromkeys(e.strip().lower() for e in value))
        if len(emails) > 10:
            raise serializers.ValidationError("No máximo 10 destinatários.")
        return emails
