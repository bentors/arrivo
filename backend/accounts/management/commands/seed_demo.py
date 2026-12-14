import random
import secrets
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction
from django.utils import timezone

from accounts.demo import DEMO_EMAIL, VIEWER_EMAIL, VIEWER_PASSWORD
from accounts.models import Membership, Organization, Role, User
from alerts.models import AlertSetting
from ingestion.models import InboundEvent
from ingestion.tasks import process_inbound_event
from orders.models import EventType, Order
from sla.calendar import clock_status, compute_due_at
from sla.models import ClockStatus, SlaPolicy, SlaStage, StoreDayOff
from sla.services import DEFAULT_TARGETS
from stores.models import ApiKey, Store
from tenancy.context import tenant_context

ORG_NAME = "Loja Demo"
STORES = ["Aurora Casa & Decoração", "Café Serra Verde"]
TZ = ZoneInfo("America/Sao_Paulo")
S = ClockStatus
WEEKS = 12  # the overview chart's span
PER_STORE_WEEK = 5  # finished orders per store per week
# share of finished orders that meet their SLA, oldest week first (a couple of weak weeks)
ON_TIME_RATE = [0.92, 0.88, 0.95, 0.84, 0.70, 0.90, 0.97, 0.86, 0.93, 0.74, 0.89, 0.94]
# open/canceled scenario -> number of orders (split across the stores)
SCENARIOS = {
    "transit_ok": 10,
    "transit_at_risk": 6,
    "transit_breached": 7,
    "handling_ok": 8,
    "handling_at_risk": 4,
    "handling_breached": 4,
    "placed": 4,
    "canceled": 3,
}


def _now() -> datetime:
    return timezone.now().replace(second=0, microsecond=0)


def _hours(rng: random.Random, lo: float, hi: float) -> timedelta:
    return timedelta(minutes=rng.randint(int(lo * 60), int(hi * 60)))


def _start_with_status(
    rng: random.Random, now: datetime, stage: SlaStage, status: ClockStatus, max_days: int
) -> datetime:
    """A start time at which the real SLA rules put an open clock in `status` right now."""
    target = DEFAULT_TARGETS[stage]
    found = []
    for step in range(1, max_days * 96):  # 15-minute grid, going back in time
        start = now - timedelta(minutes=15 * step)
        due = compute_due_at(start, target, TZ, ())
        if clock_status(
            started_at=start, due_at=due, finished_at=None, canceled=False, now=now
        ) == (status):
            found.append(start)
    if not found and status == S.AT_RISK:
        # the at-risk window is the last fifth of a span that ends on a business day, so on a
        # weekend or holiday no open clock is at risk: show an on-track one instead
        return _start_with_status(rng, now, stage, S.ON_TRACK, max_days)
    return rng.choice(found)


def _finished(
    rng: random.Random, lo: datetime, hi: datetime, on_time: bool
) -> list[tuple[str, datetime]]:
    """A delivered order whose delivery falls in [lo, hi]; late ones miss both SLA clocks."""
    ev = EventType
    delivered = lo + (hi - lo) * rng.random()
    if on_time:
        shipped = delivered - _hours(rng, 24, 96)
        paid = shipped - _hours(rng, 2, 30)
    else:
        target = DEFAULT_TARGETS[SlaStage.TRANSIT]
        shipped = rng.choice(
            [
                delivered - timedelta(hours=h)
                for h in range(24 * 8, 24 * 16, 6)
                if compute_due_at(delivered - timedelta(hours=h), target, TZ, ()) < delivered
            ]
        )
        paid = shipped - _hours(rng, 24 * 5, 24 * 7)
    return [(ev.PAID, paid), (ev.SHIPPED, shipped), (ev.DELIVERED, delivered)]


def _timeline(rng: random.Random, now: datetime, scenario: str) -> list[tuple[str, datetime]]:
    """Event (type, time) pairs for one order of the scenario."""
    H = SlaStage.HANDLING
    ev = EventType
    if scenario.startswith("transit"):
        status = {"ok": S.ON_TRACK, "at_risk": S.AT_RISK, "breached": S.BREACHED}[
            scenario.removeprefix("transit_")
        ]
        shipped = _start_with_status(rng, now, SlaStage.TRANSIT, status, 20)
        return [(ev.PAID, shipped - _hours(rng, 2, 30)), (ev.SHIPPED, shipped)]
    if scenario.startswith("handling"):
        status = {"ok": S.ON_TRACK, "at_risk": S.AT_RISK, "breached": S.BREACHED}[
            scenario.removeprefix("handling_")
        ]
        return [(ev.PAID, _start_with_status(rng, now, H, status, 12))]
    if scenario == "canceled":
        paid = now - timedelta(days=rng.randint(2, 20))
        return [(ev.PAID, paid), (ev.CANCELED, paid + _hours(rng, 1, 20))]
    return []  # placed: created, never paid


class Command(BaseCommand):
    help = "Fill the dev database with fictional demo data (dev only; never run in production)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--reset", action="store_true", help="delete the demo org first")
        parser.add_argument("--force", action="store_true", help="run even when DEBUG is off")
        parser.add_argument(
            "--password", help="owner password (default: dev password in DEBUG, random otherwise)"
        )
        parser.add_argument("--seed", type=int, default=42)

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG and not options["force"]:
            raise CommandError("DEBUG is off: refusing to seed demo data (use --force).")
        # only the org owned by the demo user: a real tenant with the same name is left alone
        existing = Organization.objects.filter(
            name=ORG_NAME, memberships__user__email=DEMO_EMAIL, memberships__role=Role.OWNER
        ).first()
        if existing and not options["reset"]:
            raise CommandError(f'"{ORG_NAME}" already exists. Use --reset to recreate it.')
        if not options["password"]:
            # the dev default is public: outside DEBUG the owner gets a random, unprinted one
            options["password"] = "demo-arrivo-123" if settings.DEBUG else secrets.token_urlsafe(24)
        with transaction.atomic():
            if existing:
                self._delete(existing)
            self._seed(options)

    def _seed(self, options: dict[str, Any]) -> None:
        rng = random.Random(options["seed"])  # noqa: S311 - fixture data, not security
        now = _now()
        user, _ = User.objects.get_or_create(email=DEMO_EMAIL)
        user.set_password(options["password"])
        user.save()
        org = Organization.objects.create(name=ORG_NAME)
        Membership.objects.create(user=user, organization=org, role=Role.OWNER)
        viewer, _ = User.objects.get_or_create(email=VIEWER_EMAIL)
        viewer.set_password(VIEWER_PASSWORD)
        viewer.save()
        Membership.objects.create(user=viewer, organization=org, role=Role.VIEWER)

        with tenant_context(org.id):
            stores = [
                Store.objects.create(organization=org, name=n, timezone=str(TZ)) for n in STORES
            ]
            for store in stores:
                # no recipients: the hourly alert task must never email from demo data
                AlertSetting.objects.create(organization=org, store=store, recipients=[])
        counts: dict[str, int] = {}
        number = 1000
        local = now.astimezone(TZ)
        first = datetime.combine(local.date(), datetime.min.time(), TZ) - timedelta(
            days=local.weekday() + 7 * (WEEKS - 1)
        )
        for week in range(WEEKS):
            lo = first + timedelta(weeks=week)
            hi = min(lo + timedelta(weeks=1) - timedelta(minutes=1), now - timedelta(hours=2))
            for store in stores:
                for _ in range(PER_STORE_WEEK):
                    number += 1
                    on_time = rng.random() < ON_TIME_RATE[week]
                    events = _finished(rng, lo, max(hi, lo), on_time)
                    self._ingest(rng, org, store, f"DEMO-{number}", now, events)
        for scenario, total in SCENARIOS.items():
            for i in range(total):
                number += 1
                store = stores[0 if i % 3 else 1]  # two thirds / one third
                self._ingest(rng, org, store, f"DEMO-{number}", now, _timeline(rng, now, scenario))
        with tenant_context(org.id):
            for stage in ("placed", "paid", "shipped", "delivered", "canceled"):
                counts[stage] = Order.objects.filter(current_stage=stage).count()
        self.stdout.write(f"Seeded {sum(counts.values())} orders: {counts}")
        if settings.DEBUG:
            self.stdout.write(f"Login: {DEMO_EMAIL} / {options['password']}")
        self.stdout.write(f"Viewer login: {VIEWER_EMAIL} / {VIEWER_PASSWORD}")

    def _ingest(
        self,
        rng: random.Random,
        org: Organization,
        store: Store,
        external_id: str,
        now: datetime,
        events: list[tuple[str, datetime]],
    ) -> None:
        placed = (
            (events[0][1] - _hours(rng, 0.2, 4))
            if events
            else now - timedelta(hours=rng.randint(1, 72))
        )
        tracking = f"AR{rng.randint(10**8, 10**9 - 1)}BR"
        ids = []
        with tenant_context(org.id):
            for n, (type_, at) in enumerate([(EventType.CREATED, placed), *events]):
                event = InboundEvent.objects.create(
                    organization=org,
                    store=store,
                    source="api",
                    external_event_id=f"{external_id}-{n}",
                    event_type=type_,
                    occurred_at=at,
                    payload={
                        "event_id": f"{external_id}-{n}",
                        "type": type_,
                        "occurred_at": at.isoformat(),
                        "order": {
                            "external_id": external_id,
                            "placed_at": placed.isoformat(),
                            "tracking_code": tracking if type_ == EventType.SHIPPED else None,
                        },
                    },
                )
                ids.append(event.id)
        for event_id in ids:  # the real processing path: timeline, stage and SLA clocks
            process_inbound_event(str(org.id), event_id)

    def _delete(self, org: Organization) -> None:
        with tenant_context(org.id):
            # Orders cascade to events, clocks and notifications.
            for model in (Order, InboundEvent, AlertSetting, SlaPolicy, StoreDayOff, ApiKey, Store):
                model.objects.all().delete()
        org.delete()
