from datetime import datetime

from django.db import connection

# One set-based insert; no row locks on clocks or orders, so it never blocks ingestion.
# RLS scopes both the read and the write to the current tenant.
_INSERT = """
insert into alerts_notification (organization_id, order_id, stage, level, created_at, emailed_at)
select c.organization_id, c.order_id, c.stage, c.status, %(now)s, null
from sla_stageclock c
join orders_order o on o.id = c.order_id
join alerts_alertsetting s on s.store_id = o.store_id
where c.finished_at is null
  and cardinality(s.recipients) > 0
  and ((c.status = 'at_risk' and s.notify_at_risk)
    or (c.status = 'breached' and s.notify_breached))
on conflict on constraint alerts_notification_once do nothing
"""


def generate_notifications(now: datetime) -> int:
    with connection.cursor() as cursor:
        cursor.execute(_INSERT, {"now": now})
        return int(cursor.rowcount)
