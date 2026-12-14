import io
import secrets

from celery import shared_task
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.core.management import call_command
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from accounts.models import User


@shared_task  # type: ignore[untyped-decorator]
def send_password_reset_email(user_id: str) -> None:
    user = User.objects.filter(pk=user_id, is_active=True).first()
    if user is None:
        return
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = f"{settings.FRONTEND_URL}/reset-password/{uid}/{token}"
    send_mail(
        "Redefinição de senha do Arrivo",
        f"Para redefinir sua senha, acesse o link abaixo:\n\n{link}\n\n"
        "Se você não pediu isso, ignore este e-mail.",
        None,
        [user.email],
    )


@shared_task  # type: ignore[untyped-decorator]
def reset_demo() -> None:
    """Nightly demo reset; the owner login gets a throwaway password, only the viewer is public."""
    if not settings.DEMO_RESET:
        return
    # the command echoes the owner login: keep the throwaway password out of logs
    call_command(
        "seed_demo",
        reset=True,
        force=True,
        password=secrets.token_urlsafe(24),
        stdout=io.StringIO(),
    )
