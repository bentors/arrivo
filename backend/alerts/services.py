from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.mail import send_mail
from django.db import connection, transaction

from alerts.models import AlertLevel, AlertSetting, Notification
from sla.models import ClockStatus, SlaStage, StageClock
from stores.models import Store

MAX_LINES = 20
_LEVEL = {AlertLevel.AT_RISK: "em risco", AlertLevel.BREACHED: "atrasado"}
_STAGE = {SlaStage.HANDLING: "Preparação", SlaStage.TRANSIT: "Transporte"}

# One set-based insert; it takes only key-share locks on orders (FK check), which don't conflict
# with ingestion's no-key update lock, so it never blocks ingestion.
# RLS scopes both the read and the write to the current tenant.
_INSERT = """
insert into alerts_notification (organization_id, order_id, stage, level, created_at, emailed_at)
select c.organization_id, c.order_id, c.stage, c.status, %(now)s, null
from sla_stageclock c
join orders_order o on o.id = c.order_id
join alerts_alertsetting s on s.store_id = o.store_id
where c.finished_at is null
  and cardinality(s.recipients) > 0
  and not (c.status = 'at_risk' and exists (
    select 1 from alerts_notification n
    where n.order_id = c.order_id and n.stage = c.stage and n.level = 'breached'))
  and ((c.status = 'at_risk' and s.notify_at_risk)
    or (c.status = 'breached' and s.notify_breached))
on conflict on constraint alerts_notification_once do nothing
"""


def generate_notifications(now: datetime) -> int:
    with connection.cursor() as cursor:
        cursor.execute(_INSERT, {"now": now})
        return int(cursor.rowcount)


@dataclass(frozen=True)
class AlertItem:
    order_id: int
    external_id: str
    stage: str
    level: str
    due_at: datetime


def build_alert_email(store: Store, items: list[AlertItem]) -> tuple[str, str]:
    orders = len({i.order_id for i in items})
    noun = "pedido precisa" if orders == 1 else "pedidos precisam"
    subject = f"Arrivo: {orders} {noun} de atenção — {' '.join(store.name.split())}"
    base = f"{settings.FRONTEND_URL}/o/{store.organization_id}/stores/{store.id}/orders"
    tz = ZoneInfo(store.timezone)
    ordered = sorted(items, key=lambda i: (i.level != AlertLevel.BREACHED, i.due_at))
    lines = []
    for i in ordered[:MAX_LINES]:
        due = i.due_at.astimezone(tz).strftime("%d/%m/%Y %H:%M")
        lines.append(
            f"Pedido {i.external_id} · {_STAGE[SlaStage(i.stage)]} · "
            f"{_LEVEL[AlertLevel(i.level)]} · prazo {due}\n{base}/{i.order_id}"
        )
    n = len({i.order_id for i in ordered[MAX_LINES:]} - {i.order_id for i in ordered[:MAX_LINES]})
    if n:
        lines.append(f"+{n} outros pedidos — ver lista\n{base}")
    return subject, "\n\n".join(lines)


def send_store_alerts(store: Store, now: datetime) -> int:
    """Run inside the store's tenant_context. Locks only notification rows."""
    with transaction.atomic():
        notes = list(
            Notification.objects.filter(order__store=store, emailed_at__isnull=True)
            .select_for_update(skip_locked=True, of=("self",))
            .select_related("order")
        )
        if not notes:
            return 0
        cfg = AlertSetting.objects.filter(store=store).first()
        due = {
            (oid, stage): due_at
            for oid, stage, due_at in StageClock.objects.filter(
                order_id__in={n.order_id for n in notes}
            )
            .exclude(status=ClockStatus.CANCELED)
            .values_list("order_id", "stage", "due_at")
        }
        open_status = {
            (oid, stage): status
            for oid, stage, status in StageClock.objects.filter(
                order_id__in={n.order_id for n in notes}, finished_at__isnull=True
            ).values_list("order_id", "stage", "status")
        }
        # a clock finished as met means the order recovered: its notes are stale
        met = set(
            StageClock.objects.filter(
                order_id__in={n.order_id for n in notes}, status=ClockStatus.MET
            ).values_list("order_id", "stage")
        )
        enabled = set()
        if cfg and cfg.recipients:
            if cfg.notify_at_risk:
                enabled.add(AlertLevel.AT_RISK)
            if cfg.notify_breached:
                enabled.add(AlertLevel.BREACHED)
        # an open clock whose status moved off the note's level (e.g. a day off) makes it stale
        live = [
            n
            for n in notes
            if (n.order_id, n.stage) in due
            and (n.order_id, n.stage) not in met
            and n.level in enabled
            and open_status.get((n.order_id, n.stage), n.level) == n.level
        ]
        breached = {(n.order_id, n.stage) for n in live if n.level == AlertLevel.BREACHED}
        keep = [
            n
            for n in live
            if not (n.level == AlertLevel.AT_RISK and (n.order_id, n.stage) in breached)
        ]
        kept = {n.pk for n in keep}
        stale = [n.pk for n in notes if n.pk not in kept]
        if stale:
            Notification.objects.filter(pk__in=stale).delete()
        if not keep or cfg is None:
            return 0
        items = [
            AlertItem(n.order_id, n.order.external_id, n.stage, n.level, due[(n.order_id, n.stage)])
            for n in keep
        ]
        subject, body = build_alert_email(store, items)
        # ponytail: send happens before commit; a failed commit after a sent email re-sends it
        # next hour. Outbox table if that ever matters.
        send_mail(subject, body, None, cfg.recipients)
        Notification.objects.filter(pk__in=kept).update(emailed_at=now)
        return len(keep)
