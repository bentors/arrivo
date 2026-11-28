from typing import Any

from django.apps import AppConfig
from django.conf import settings
from django.db import connections
from django.db.models.signals import post_migrate
from psycopg import sql


def grant_app_role(using: str, **kwargs: Any) -> None:
    """Give the app role DML rights on whatever the owner role just migrated."""
    conn = connections[using]
    app = settings.DB_CREDENTIALS["app"]["USER"]
    if conn.settings_dict["USER"] == app:
        return
    role = sql.Identifier(app)
    with conn.cursor() as cur:
        cur.execute(
            sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}")
            .format(role)
            .as_string()
        )
        cur.execute(
            sql.SQL("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}")
            .format(role)
            .as_string()
        )


class TenancyConfig(AppConfig):
    name = "tenancy"

    def ready(self) -> None:
        post_migrate.connect(grant_app_role, dispatch_uid="tenancy-grants")
