"""Per-user integrations (Notion first). Secrets are stored encrypted by the app, never in plain text.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"

UP = """
create table integrations (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references profiles(id) on delete cascade,
  provider text not null check (provider in ('notion')),
  secret_enc text not null,
  config jsonb not null default '{}',
  created_at timestamptz not null default now(),
  last_used_at timestamptz,
  unique (owner_id, provider)
);

do $$
begin
  if exists (select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace
             where n.nspname = 'auth' and p.proname = 'uid') then
    alter table integrations enable row level security;
    create policy own_rows on integrations for all using (owner_id = auth.uid()) with check (owner_id = auth.uid());
  end if;
end $$;
"""


def _split(sql: str) -> list[str]:
    """One statement per call (asyncpg), keeping the $$ block whole."""
    out, buf, in_dollar = [], [], False
    for line in sql.splitlines():
        buf.append(line)
        in_dollar ^= line.count("$$") % 2 == 1
        if not in_dollar and line.rstrip().endswith(";"):
            out.append("\n".join(buf).strip())
            buf = []
    return [s for s in out if s]


def upgrade() -> None:
    for stmt in _split(UP):
        op.execute(stmt)


def downgrade() -> None:
    op.execute("drop table if exists integrations")
