"""Batches (PDF pages and multi-file uploads) and a per-analysis cap on region questions.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"

UP = """
create table batches (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references profiles(id) on delete cascade,
  project_id uuid references projects(id) on delete set null,
  label text not null check (length(label) between 1 and 200),
  created_at timestamptz not null default now()
);
create index batches_owner_idx on batches (owner_id, created_at desc);

alter table analyses add column batch_id uuid references batches(id) on delete set null;
alter table analyses add column batch_index int;
create index analyses_batch_idx on analyses (batch_id, batch_index) where batch_id is not null;

alter table analyses add column region_count int not null default 0;

do $$
begin
  if exists (select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace
             where n.nspname = 'auth' and p.proname = 'uid') then
    alter table batches enable row level security;
    create policy own_rows on batches for all using (owner_id = auth.uid()) with check (owner_id = auth.uid());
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
    op.execute("alter table analyses drop column if exists region_count")
    op.execute("drop index if exists analyses_batch_idx")
    op.execute("alter table analyses drop column if exists batch_index")
    op.execute("alter table analyses drop column if exists batch_id")
    op.execute("drop table if exists batches")
