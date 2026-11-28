from django.db import migrations

_EXPR = "nullif(current_setting('app.current_org', true), '')::uuid"


def enable_rls(table: str) -> migrations.RunSQL:
    return migrations.RunSQL(
        sql=f"""
        alter table {table} enable row level security;
        alter table {table} force row level security;
        create policy tenant_isolation on {table}
          using (organization_id = {_EXPR})
          with check (organization_id = {_EXPR});
        """,
        reverse_sql=f"""
        drop policy tenant_isolation on {table};
        alter table {table} no force row level security;
        alter table {table} disable row level security;
        """,
    )
