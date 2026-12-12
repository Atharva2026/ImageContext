"""Study sets: flashcards and quiz questions generated from a project's analyses.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"

UP = """
create table study_sets (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references profiles(id) on delete cascade,
  project_id uuid not null references projects(id) on delete cascade,
  model text not null,
  cards jsonb not null default '[]',
  questions jsonb not null default '[]',
  sources jsonb not null default '{}',
  created_at timestamptz not null default now()
);
create index study_sets_project_idx on study_sets (project_id, created_at desc);

do $$
begin
  if exists (select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace
             where n.nspname = 'auth' and p.proname = 'uid') then
    alter table study_sets enable row level security;
    create policy own_rows on study_sets for all using (owner_id = auth.uid()) with check (owner_id = auth.uid());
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
    op.execute("drop table if exists study_sets")
