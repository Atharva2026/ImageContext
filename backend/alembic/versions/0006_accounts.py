"""Built-in accounts (AUTH_MODE=local): email + scrypt password hash, one row per profile.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"

UP = """
create table accounts (
  id uuid primary key references profiles(id) on delete cascade,
  email text not null unique check (email = lower(email) and length(email) between 3 and 254),
  password_hash text not null,
  token_version int not null default 1,
  failed_attempts int not null default 0,
  locked_until timestamptz,
  created_at timestamptz not null default now(),
  last_login_at timestamptz
);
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
    op.execute("drop table if exists accounts")
