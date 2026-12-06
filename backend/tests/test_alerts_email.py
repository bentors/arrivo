from datetime import UTC, datetime, timedelta
from itertools import count

import pytest
from django.conf import settings
from django.core import mail

from alerts.models import AlertSetting, Notification
from alerts.services import AlertItem, build_alert_email
from alerts.tasks import send_alert_emails
from orders.models import Order
from sla.models import ClockStatus, SlaStage, StageClock
from stores.models import Store
from tenancy.context import tenant_context
from tests.factories import make_org, make_store

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 5, 12, tzinfo=UTC)
START = datetime(2026, 12, 1, 10, tzinfo=UTC)
_ids = count()


def alert(
    store: Store,
    level: str = "breached",
    *,
    due: datetime = START + timedelta(days=10),
    clock_status: str | None = None,
    stage: str = SlaStage.HANDLING,
) -> Order:
    with tenant_context(store.organization_id):
        order: Order = Order.objects.create(
            organization_id=store.organization_id,
            store=store,
            external_id=f"O-{next(_ids)}",
            current_stage="paid",
            placed_at=START,
        )
        StageClock.objects.create(
            organization_id=store.organization_id,
            order=order,
            stage=stage,
            target_business_days=2,
            started_at=START,
            due_at=due,
            status=clock_status or level,
        )
        Notification.objects.create(
            organization_id=store.organization_id, order=order, stage=stage, level=level
        )
    return order


def setting(store: Store, recipients: list[str] | None = None, **kw: bool) -> None:
    with tenant_context(store.organization_id):
        AlertSetting.objects.create(
            organization_id=store.organization_id,
            store=store,
            recipients=["a@x.com"] if recipients is None else recipients,
            **kw,
        )


@pytest.fixture(autouse=True)
def _now(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("alerts.tasks.timezone.now", lambda: NOW)


def emailed(store: Store) -> list[datetime | None]:
    with tenant_context(store.organization_id):
        return list(
            Notification.objects.filter(order__store=store).values_list("emailed_at", flat=True)
        )


def test_one_email_per_store() -> None:
    org = make_org()
    one, two = make_store(org, "A"), make_store(org, "B")
    setting(one, ["one@x.com"])
    setting(two, ["two@x.com"])
    o1, o2 = alert(one), alert(two)
    assert send_alert_emails() == 2
    by_to = {m.to[0]: m for m in mail.outbox}
    assert len(mail.outbox) == 2
    assert o1.external_id in by_to["one@x.com"].body
    assert o2.external_id not in by_to["one@x.com"].body
    assert o2.external_id in by_to["two@x.com"].body
    assert o1.external_id not in by_to["two@x.com"].body


def test_marks_emailed_and_second_run_sends_nothing() -> None:
    store = make_store(make_org())
    setting(store)
    alert(store)
    alert(store, "at_risk")
    send_alert_emails()
    assert emailed(store) == [NOW, NOW]
    assert send_alert_emails() == 0
    assert len(mail.outbox) == 1


def test_body_shape() -> None:
    store = make_store(make_org())
    setting(store)
    order = alert(store, due=datetime(2026, 12, 11, 13, 5, tzinfo=UTC))
    send_alert_emails()
    msg = mail.outbox[0]
    assert msg.subject == "Arrivo: 1 pedido precisa de atenção — Loja"
    assert (
        f"Pedido {order.external_id} · Preparação · atrasado · prazo 11/12/2026 10:05" in msg.body
    )
    assert (
        f"{settings.FRONTEND_URL}/o/{store.organization_id}/stores/{store.id}/orders/{order.id}"
        in msg.body
    )

    mail.outbox.clear()
    alert(store)
    alert(store, "at_risk")
    alert(store, stage=SlaStage.TRANSIT)
    send_alert_emails()
    assert mail.outbox[0].subject == "Arrivo: 3 pedidos precisam de atenção — Loja"
    assert "Transporte" in mail.outbox[0].body


def test_cap_at_20_most_urgent_first() -> None:
    store = make_store(make_org())
    setting(store)
    base = START + timedelta(days=10)
    for i in range(20):
        alert(store, "at_risk", due=base + timedelta(hours=i))
    # created in descending due order, so pk order differs from the expected order
    late = [alert(store, "breached", due=base + timedelta(hours=i + 30)) for i in (4, 3, 2, 1, 0)]
    late.reverse()
    send_alert_emails()
    body = mail.outbox[0].body
    lines = [ln for ln in body.splitlines() if ln.startswith("Pedido ")]
    assert len(lines) == 20
    assert [ln.split()[1] for ln in lines[:5]] == [o.external_id for o in late]
    assert "+5 outros pedidos — ver lista" in body
    assert (
        f"{settings.FRONTEND_URL}/o/{store.organization_id}/stores/{store.id}/orders\n"
        in body + "\n"
    )
    assert all(e == NOW for e in emailed(store)) and len(emailed(store)) == 25


def test_stale_notifications_deleted() -> None:
    org = make_org()
    store, empty = make_store(org, "A"), make_store(org, "B")
    setting(store, notify_at_risk=False)
    setting(empty, [])
    keep = alert(store)
    alert(store, "breached", clock_status=ClockStatus.CANCELED)
    alert(store, "at_risk")  # level disabled
    gone = alert(store)
    with tenant_context(org.id):
        StageClock.objects.filter(order=gone).delete()
    alert(empty)
    assert send_alert_emails() == 1
    assert len(mail.outbox) == 1
    assert keep.external_id in mail.outbox[0].body
    for s in (store, empty):
        with tenant_context(org.id):
            left = Notification.objects.filter(order__store=s).count()
        assert left == (1 if s == store else 0)


def test_subject_survives_newline_in_store_name() -> None:
    store = make_store(make_org(), "Loja\nNova")
    setting(store)
    alert(store)
    assert send_alert_emails() == 1
    assert "Loja Nova" in mail.outbox[0].subject


def test_failing_store_does_not_block_others(monkeypatch: pytest.MonkeyPatch) -> None:
    org, other = make_org(), make_org("Other")
    bad, good, far = make_store(org, "Bad"), make_store(org, "Good"), make_store(other, "Far")
    setting(bad, ["bad@x.com"])
    setting(good, ["good@x.com"])
    setting(far, ["far@x.com"])
    alert(bad)
    alert(good)
    alert(far)
    real = mail.send_mail

    def flaky(subject: str, message: str, from_email: str | None, recipients: list[str]) -> int:
        if recipients == ["bad@x.com"]:
            raise OSError("smtp down")
        return real(subject, message, from_email, recipients)

    monkeypatch.setattr("alerts.services.send_mail", flaky)
    assert send_alert_emails() == 2
    assert sorted(m.to[0] for m in mail.outbox) == ["far@x.com", "good@x.com"]
    assert emailed(bad) == [None]
    assert emailed(good) == [NOW]
    assert emailed(far) == [NOW]


def test_at_risk_note_deleted_when_clock_back_on_track() -> None:
    store = make_store(make_org())
    setting(store)
    alert(store, "at_risk", clock_status=ClockStatus.ON_TRACK)
    assert send_alert_emails() == 0
    assert mail.outbox == []
    with tenant_context(store.organization_id):
        assert Notification.objects.filter(order__store=store).count() == 0


def test_breached_supersedes_at_risk_for_same_stage() -> None:
    store = make_store(make_org())
    setting(store)
    order = alert(store)
    with tenant_context(store.organization_id):
        Notification.objects.create(
            organization_id=store.organization_id,
            order=order,
            stage=SlaStage.HANDLING,
            level="at_risk",
        )
    assert send_alert_emails() == 1
    assert mail.outbox[0].body.count("Pedido") == 1
    assert "atrasado" in mail.outbox[0].body
    assert "em risco" not in mail.outbox[0].body
    with tenant_context(store.organization_id):
        assert list(Notification.objects.values_list("level", flat=True)) == ["breached"]


def test_breached_note_deleted_when_open_clock_moves_back_to_at_risk() -> None:
    store = make_store(make_org())
    setting(store)
    order = alert(store)
    with tenant_context(store.organization_id):
        StageClock.objects.filter(order=order).update(status=ClockStatus.AT_RISK)
    assert send_alert_emails() == 0
    assert mail.outbox == []
    with tenant_context(store.organization_id):
        assert Notification.objects.filter(order__store=store).count() == 0


def _item(order_id: int, stage: str, hour: int) -> AlertItem:
    return AlertItem(order_id, f"O-{order_id}", stage, "breached", START + timedelta(hours=hour))


def test_tail_counts_only_unlisted_orders() -> None:
    store = make_store(make_org())
    listed = [_item(i, "handling", i) for i in range(20)]
    # 21st item is another stage of an already-listed order: nobody is left out
    _, body = build_alert_email(store, [*listed, _item(0, "transit", 99)])
    assert "outros pedidos" not in body
    # 2 unlisted orders, one with two stage notes
    extra = [_item(100, "handling", 98), _item(100, "transit", 99), _item(101, "handling", 99)]
    _, body = build_alert_email(store, [*listed, *extra])
    assert "+2 outros pedidos — ver lista" in body


def test_no_tail_when_all_orders_listed() -> None:
    store = make_store(make_org())
    setting(store)
    base = START + timedelta(days=10)
    for i in range(20):
        alert(store, "breached", due=base + timedelta(hours=i))
    send_alert_emails()
    assert "outros pedidos" not in mail.outbox[0].body


def test_finished_met_note_deleted_but_missed_sent() -> None:
    store = make_store(make_org())
    setting(store)
    met = alert(store, "at_risk")
    missed = alert(store, "breached")
    with tenant_context(store.organization_id):
        StageClock.objects.filter(order=met).update(
            status=ClockStatus.MET, finished_at=START + timedelta(days=1)
        )
        StageClock.objects.filter(order=missed).update(
            status=ClockStatus.MISSED, finished_at=START + timedelta(days=11)
        )
    assert send_alert_emails() == 1
    body = mail.outbox[0].body
    assert missed.external_id in body
    assert met.external_id not in body
    with tenant_context(store.organization_id):
        assert Notification.objects.filter(order=met).count() == 0
