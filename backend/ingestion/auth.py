import hmac
import time
from datetime import timedelta
from typing import Any, cast

from django.contrib.auth.models import AnonymousUser
from django.db.models import Q
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed, Throttled
from rest_framework.request import Request
from rest_framework.throttling import SimpleRateThrottle

from ingestion.signing import MAX_SKEW_SECONDS, sign
from stores.crypto import decrypt
from stores.models import ApiKey

LAST_USED_RESOLUTION = timedelta(minutes=1)


class FailedAuthThrottle(SimpleRateThrottle):
    """Counts failed signature auth per client IP; only failures are recorded."""

    scope = "events_auth_fail"
    num_requests: int  # set by SimpleRateThrottle.__init__; missing from the stubs
    duration: int

    def get_cache_key(self, request: Request, view: Any) -> str | None:
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}

    def _load(self, request: Request) -> None:
        self.key = self.get_cache_key(request, None)
        self.history = self.cache.get(self.key, [])
        self.now = self.timer()
        while self.history and self.history[-1] <= self.now - self.duration:
            self.history.pop()

    def check(self, request: Request) -> None:
        self._load(request)
        if len(self.history) >= self.num_requests:
            raise Throttled(wait=self.wait())

    def record(self, request: Request) -> None:
        self._load(request)
        self.history.insert(0, self.now)
        self.cache.set(self.key, self.history, self.duration)


class SignatureAuthentication(BaseAuthentication):
    """Authenticates a request by the HMAC signature of its exact raw body."""

    def authenticate(self, request: Request) -> tuple[AnonymousUser, ApiKey] | None:
        throttle = FailedAuthThrottle()
        throttle.check(request)
        try:
            return self._authenticate(request)
        except AuthenticationFailed:
            throttle.record(request)
            raise

    def _authenticate(self, request: Request) -> tuple[AnonymousUser, ApiKey] | None:
        key_id = request.headers.get("X-Arrivo-Key-Id")
        timestamp = request.headers.get("X-Arrivo-Timestamp")
        signature = request.headers.get("X-Arrivo-Signature")
        if key_id is None and timestamp is None and signature is None:
            return None
        if not key_id or not timestamp or not signature:
            raise AuthenticationFailed("Missing signature headers.")

        if not (timestamp.isascii() and timestamp.isdigit() and len(timestamp) <= 10):
            raise AuthenticationFailed("Timestamp out of range.")
        if abs(time.time() - int(timestamp)) > MAX_SKEW_SECONDS:
            raise AuthenticationFailed("Timestamp out of range.")

        # The one request path with no tenant yet: the key itself says which
        # organization this is (architecture section 9). stores_apikey is not
        # under RLS, so the base manager is the narrow way to look it up.
        key = ApiKey._base_manager.filter(key_id=key_id, revoked_at__isnull=True).first()
        if key is None:
            raise AuthenticationFailed("Invalid signature.")

        # request.body is the exact raw bytes: DRF has not parsed the stream yet.
        expected = sign(decrypt(bytes(key.secret_encrypted)), timestamp, request.body)
        if not hmac.compare_digest(expected.encode(), signature.encode()):
            raise AuthenticationFailed("Invalid signature.")

        # Only write when stale: ATOMIC_REQUESTS keeps the row lock until commit,
        # so an update per request would serialize requests per key.
        now = timezone.now()
        ApiKey._base_manager.filter(pk=key.pk).filter(
            Q(last_used_at__isnull=True) | Q(last_used_at__lt=now - LAST_USED_RESOLUTION)
        ).update(last_used_at=now)
        return AnonymousUser(), key

    def authenticate_header(self, request: Request) -> str:
        return "ArrivoSignature"


class EventThrottle(SimpleRateThrottle):
    scope = "events"

    def get_cache_key(self, request: Request, view: Any) -> str | None:
        if request.auth is None:
            return None
        return self.cache_format % {"scope": self.scope, "ident": cast(ApiKey, request.auth).key_id}
