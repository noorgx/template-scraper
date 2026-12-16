"""Template store. One active template per site (partial unique index); every version is kept
with what it cost to write. Drift events double as the repair queue (claimed with SKIP LOCKED)."""

from __future__ import annotations

import os

from psycopg_pool import ConnectionPool

DDL = """
create table if not exists sites (
  id text primary key,
  kind text not null,
  start_url text not null,
  sample_urls jsonb not null,
  render text not null default 'http' check (render in ('http', 'browser')),
  created_at timestamptz not null default now()
);

create table if not exists templates (
  id bigserial primary key,
  site_id text not null references sites(id) on delete cascade,
  version int not null,
  template jsonb not null,
  status text not null check (status in ('active', 'retired', 'rejected')),
  source text not null check (source in ('generate', 'repair', 'manual')),
  prompt_version text not null,
  model text not null,
  attempts int not null,
  input_tokens int not null default 0,
  output_tokens int not null default 0,
  usd numeric(12, 6) not null default 0,
  validation jsonb not null,
  created_at timestamptz not null default now(),
  unique (site_id, version)
);
create unique index if not exists templates_one_active on templates (site_id) where status = 'active';

create table if not exists runs (
  id bigserial primary key,
  site_id text not null references sites(id) on delete cascade,
  template_version int not null,
  runner text not null check (runner in ('rust', 'python')),
  pages int not null,
  items int not null,
  empty_pages int not null,
  errors int not null,
  fill jsonb not null,
  seconds numeric(10, 3) not null,
  drift boolean not null,
  created_at timestamptz not null default now()
);
create index if not exists runs_by_site on runs (site_id, created_at desc);

create table if not exists drift_events (
  id bigserial primary key,
  site_id text not null references sites(id) on delete cascade,
  run_id bigint not null references runs(id) on delete cascade,
  template_version int not null,
  problems jsonb not null,
  status text not null default 'open' check (status in ('open', 'repairing', 'repaired', 'failed')),
  repaired_version int,
  attempts int not null default 0,
  locked_until timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
-- One open event per site: a second drifting run joins the open one instead of queueing another repair.
create unique index if not exists drift_one_open on drift_events (site_id) where status in ('open', 'repairing');
"""


def make_pool(dsn: str | None = None) -> ConnectionPool:
    pool = ConnectionPool(
        dsn or os.environ.get("DATABASE_URL", "postgresql://ts:ts_local_only@127.0.0.1:54470/ts"),
        min_size=1,
        max_size=10,
        open=True,
    )
    with pool.connection() as c:
        c.execute(DDL)
    return pool
