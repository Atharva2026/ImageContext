"""Initial schema (blueprint §11): every app table carries owner_id; jobs table is the queue.

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None

EMBED_DIM = 768

UP = """
create extension if not exists pgcrypto;
create extension if not exists pg_trgm;

create table profiles (
  id uuid primary key,                       -- = auth.users.id
  display_name text,
  daily_quota int not null default 50,
  created_at timestamptz not null default now()
);

create table projects (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references profiles(id) on delete cascade,
  name text not null check (length(name) between 1 and 120),
  description text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index projects_owner_idx on projects (owner_id, created_at desc);

create table images (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references profiles(id) on delete cascade,
  project_id uuid references projects(id) on delete set null,
  storage_path text not null,
  original_filename text not null,
  mime_type text not null,
  bytes int not null,
  width int not null,
  height int not null,
  sha256 text not null,
  phash text not null,
  exif_stripped boolean not null default true,
  original_meta jsonb not null default '{}'::jsonb,   -- dims/format of the upload, never EXIF contents
  created_at timestamptz not null default now(),
  unique (owner_id, sha256)
);
create index images_owner_idx on images (owner_id, created_at desc);

create table analyses (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references profiles(id) on delete cascade,
  image_id uuid not null references images(id) on delete cascade,
  project_id uuid references projects(id) on delete set null,
  specimen_no int not null,
  mode_requested text not null check (mode_requested in ('auto','ui','diagram','document','chart','general')),
  mode_detected text,
  route_confidence real,
  status text not null default 'queued' check (status in ('queued','running','succeeded','partial','failed')),
  model text,
  prompt_version text not null,
  schema_version text not null,
  custom_instructions text,
  cache_key text,
  cached_from uuid references analyses(id) on delete set null,
  input_tokens int not null default 0,
  output_tokens int not null default 0,
  cost_usd numeric(10,6) not null default 0,
  latency_ms int not null default 0,
  attempts int not null default 0,
  first_pass_valid boolean,
  stages jsonb not null default '[]'::jsonb,
  error_code text,
  error_message text,
  chat_count int not null default 0,
  regen_count int not null default 0,
  current_version_id uuid,
  created_at timestamptz not null default now(),
  finished_at timestamptz
);
create index analyses_owner_idx on analyses (owner_id, created_at desc);
create index analyses_cache_idx on analyses (owner_id, cache_key) where status = 'succeeded';
create index analyses_project_idx on analyses (project_id);

create table context_versions (
  id uuid primary key default gen_random_uuid(),
  analysis_id uuid not null references analyses(id) on delete cascade,
  owner_id uuid not null references profiles(id) on delete cascade,
  version_no int not null,
  json_content jsonb not null,
  markdown text not null,
  overrides jsonb not null default '{}'::jsonb,       -- user Markdown per edited block path
  source text not null check (source in ('model','user','regen')),
  edited_paths text[] not null default '{}',
  note text,
  created_at timestamptz not null default now(),
  unique (analysis_id, version_no)
);
create index context_versions_json_gin on context_versions using gin (json_content jsonb_path_ops);
alter table analyses add constraint analyses_current_version_fk
  foreign key (current_version_id) references context_versions(id) on delete set null;

create table context_chunks (
  id uuid primary key default gen_random_uuid(),
  analysis_id uuid not null references analyses(id) on delete cascade,
  owner_id uuid not null references profiles(id) on delete cascade,
  project_id uuid,
  mode text,
  section text not null,
  element_id text,
  label text,
  kind text,
  box_2d int[],
  content text not null,
  tsv tsvector generated always as (to_tsvector('simple', content)) stored,
  embedding real[]                         -- becomes vector(768) below when pgvector exists
);
create index context_chunks_tsv_gin on context_chunks using gin (tsv);
create index context_chunks_owner_idx on context_chunks (owner_id, project_id);
create index context_chunks_trgm on context_chunks using gin (content gin_trgm_ops);

create table jobs (
  id uuid primary key default gen_random_uuid(),
  analysis_id uuid not null references analyses(id) on delete cascade,
  kind text not null default 'analyze',
  status text not null default 'queued' check (status in ('queued','running','done','failed')),
  run_after timestamptz not null default now(),
  attempts int not null default 0,
  locked_at timestamptz,
  heartbeat_at timestamptz,
  last_error text,
  created_at timestamptz not null default now()
);
create index jobs_status_run_after_idx on jobs (status, run_after);
create unique index jobs_one_active_per_analysis on jobs (analysis_id) where status in ('queued','running');

create table job_events (
  id bigserial primary key,
  analysis_id uuid not null references analyses(id) on delete cascade,
  event text not null,
  data jsonb not null,
  created_at timestamptz not null default now()
);
create index job_events_analysis_idx on job_events (analysis_id, id);

create table chat_messages (
  id uuid primary key default gen_random_uuid(),
  analysis_id uuid references analyses(id) on delete cascade,
  project_id uuid references projects(id) on delete cascade,
  owner_id uuid not null references profiles(id) on delete cascade,
  role text not null check (role in ('user','assistant','summary')),
  content text not null,
  cited_ids text[] not null default '{}',
  tokens int not null default 0,
  created_at timestamptz not null default now()
);
create index chat_messages_thread_idx on chat_messages (analysis_id, created_at);
create index chat_messages_project_idx on chat_messages (project_id, created_at);

create table api_tokens (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references profiles(id) on delete cascade,
  token_hash text not null unique,
  prefix text not null,
  label text not null,
  last_used_at timestamptz,
  created_at timestamptz not null default now()
);

create table usage_events (
  id bigserial primary key,
  owner_id uuid not null references profiles(id) on delete cascade,
  analysis_id uuid references analyses(id) on delete set null,
  kind text not null,                 -- analysis | chat | regenerate | embed
  input_tokens int not null default 0,
  output_tokens int not null default 0,
  cost_usd numeric(10,6) not null default 0,
  refunded boolean not null default false,
  created_at timestamptz not null default now()
);
create index usage_events_owner_day_idx on usage_events (owner_id, created_at desc);
"""

# Row-Level Security as the second wall (blueprint §14). Only applied on Supabase, where auth.uid() exists;
# FastAPI connects with a role that bypasses RLS and filters by owner_id itself.
RLS = """
do $$
declare t text;
begin
  if exists (select 1 from pg_proc p join pg_namespace n on n.oid = p.pronamespace
             where n.nspname = 'auth' and p.proname = 'uid') then
    foreach t in array array['projects','images','analyses','context_versions','context_chunks',
                             'chat_messages','api_tokens','usage_events'] loop
      execute format('alter table %I enable row level security', t);
      execute format('create policy own_rows on %I for all using (owner_id = auth.uid()) with check (owner_id = auth.uid())', t);
    end loop;
    alter table profiles enable row level security;
    create policy own_profile on profiles for all using (id = auth.uid()) with check (id = auth.uid());
    alter table jobs enable row level security;        -- no policy: only the backend touches jobs
    alter table job_events enable row level security;
  end if;
end $$;
"""


# pgvector on Supabase (and any Postgres that has it); a real[] column with in-app cosine otherwise.
VECTOR = f"""
do $$
begin
  if exists (select 1 from pg_available_extensions where name = 'vector') then
    create extension if not exists vector;
    alter table context_chunks alter column embedding type vector({EMBED_DIM}) using embedding::vector({EMBED_DIM});
    create index context_chunks_embedding_hnsw on context_chunks using hnsw (embedding vector_cosine_ops);
  end if;
end $$;
"""


def _statements(sql: str) -> list[str]:
    """asyncpg runs one statement per call: split on top-level semicolons, keeping $$ blocks whole."""
    out, buf, in_dollar = [], [], False
    for line in sql.splitlines():
        if line.strip().startswith("--") and not buf:
            continue
        buf.append(line)
        in_dollar ^= line.count("$$") % 2 == 1
        if not in_dollar and line.rstrip().endswith(";"):
            out.append("\n".join(buf).strip())
            buf = []
    if "\n".join(buf).strip():
        out.append("\n".join(buf).strip())
    return out


def upgrade() -> None:
    for sql in (UP, VECTOR, RLS):
        for stmt in _statements(sql):
            op.execute(stmt)


def downgrade() -> None:
    for t in ["usage_events", "api_tokens", "chat_messages", "job_events", "jobs", "context_chunks"]:
        op.execute(f"drop table if exists {t} cascade")
    op.execute("alter table if exists analyses drop constraint if exists analyses_current_version_fk")
    for t in ["context_versions", "analyses", "images", "projects", "profiles"]:
        op.execute(f"drop table if exists {t} cascade")
