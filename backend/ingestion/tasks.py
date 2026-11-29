from celery import shared_task


@shared_task  # type: ignore[untyped-decorator]
def process_inbound_event(org_id: str, event_id: int) -> None: ...
