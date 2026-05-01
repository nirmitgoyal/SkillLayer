CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS workspaces (
  id text PRIMARY KEY,
  name text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS users (
  id text PRIMARY KEY,
  workspace_id text NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  display_name text NOT NULL,
  email text NOT NULL,
  role text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sources (
  id text PRIMARY KEY,
  workspace_id text NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  type text NOT NULL CHECK (type IN ('slack', 'notion', 'gmail', 'linear')),
  display_name text NOT NULL,
  status text NOT NULL,
  scope text[] NOT NULL,
  object_count integer NOT NULL DEFAULT 0,
  permissions_mode text NOT NULL CHECK (permissions_mode = 'source_acl'),
  last_sync_at timestamptz,
  rate_limited_until timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS connector_accounts (
  id text PRIMARY KEY,
  workspace_id text NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  source text NOT NULL CHECK (source IN ('slack', 'notion', 'gmail', 'linear')),
  external_account_id text NOT NULL,
  external_account_name text NOT NULL,
  encrypted_access_token text NOT NULL,
  encrypted_refresh_token text NOT NULL,
  scopes text[] NOT NULL,
  expires_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL,
  UNIQUE (workspace_id, source)
);

CREATE TABLE IF NOT EXISTS source_objects (
  id text PRIMARY KEY,
  workspace_id text NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  source_id text NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
  external_id text NOT NULL,
  type text NOT NULL,
  url text NOT NULL,
  title text NOT NULL,
  author text NOT NULL,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL,
  acl text[] NOT NULL,
  content_hash text NOT NULL,
  UNIQUE (source_id, external_id)
);

CREATE TABLE IF NOT EXISTS evidence_chunks (
  id text PRIMARY KEY,
  workspace_id text NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  source_object_id text NOT NULL REFERENCES source_objects(id) ON DELETE CASCADE,
  source_type text NOT NULL CHECK (source_type IN ('slack', 'notion', 'gmail', 'linear')),
  source_url text NOT NULL,
  title text NOT NULL,
  author text NOT NULL,
  text text NOT NULL,
  captured_at timestamptz NOT NULL,
  acl text[] NOT NULL,
  status text NOT NULL CHECK (status IN ('current', 'conflicting', 'stale', 'deleted')),
  search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', text || ' ' || title)) STORED,
  embedding vector(16)
);

CREATE INDEX IF NOT EXISTS evidence_chunks_search_idx ON evidence_chunks USING gin(search_vector);
CREATE INDEX IF NOT EXISTS evidence_chunks_embedding_idx ON evidence_chunks USING ivfflat (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS knowledge_claims (
  id text PRIMARY KEY,
  workspace_id text NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  type text NOT NULL,
  text text NOT NULL,
  normalized_subject text NOT NULL,
  confidence numeric(4, 3) NOT NULL,
  evidence_ids text[] NOT NULL,
  status text NOT NULL,
  owner_id text REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS skills (
  id text NOT NULL,
  workspace_id text NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  title text NOT NULL,
  domain text NOT NULL,
  owner_id text REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT skills_pkey PRIMARY KEY (workspace_id, id)
);

CREATE TABLE IF NOT EXISTS skill_versions (
  id text NOT NULL,
  workspace_id text NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  skill_id text NOT NULL,
  version text NOT NULL,
  status text NOT NULL CHECK (status IN ('draft', 'approved', 'stale', 'disabled')),
  owner_id text REFERENCES users(id),
  compiled_yaml text NOT NULL,
  skill_json jsonb NOT NULL,
  approved_at timestamptz,
  expires_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT skill_versions_pkey PRIMARY KEY (workspace_id, id),
  CONSTRAINT skill_versions_workspace_skill_fkey
    FOREIGN KEY (workspace_id, skill_id) REFERENCES skills(workspace_id, id) ON DELETE CASCADE,
  CONSTRAINT skill_versions_workspace_skill_version_key UNIQUE (workspace_id, skill_id, version)
);

CREATE TABLE IF NOT EXISTS skill_reviews (
  id text PRIMARY KEY,
  workspace_id text NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  skill_id text NOT NULL,
  status text NOT NULL,
  risk text NOT NULL,
  owner_id text REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  resolved_at timestamptz,
  CONSTRAINT skill_reviews_workspace_skill_fkey
    FOREIGN KEY (workspace_id, skill_id) REFERENCES skills(workspace_id, id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS skill_conflicts (
  id text PRIMARY KEY,
  workspace_id text NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  skill_id text NOT NULL,
  doc_evidence_id text NOT NULL,
  slack_evidence_id text NOT NULL,
  source_of_truth text NOT NULL,
  stale_source text NOT NULL,
  recommended_resolution text NOT NULL,
  resolved boolean NOT NULL DEFAULT false,
  resolved_at timestamptz,
  CONSTRAINT skill_conflicts_workspace_skill_fkey
    FOREIGN KEY (workspace_id, skill_id) REFERENCES skills(workspace_id, id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sync_jobs (
  id text PRIMARY KEY,
  workspace_id text NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  source_id text REFERENCES sources(id),
  status text NOT NULL,
  started_at timestamptz NOT NULL,
  completed_at timestamptz,
  objects_indexed integer NOT NULL DEFAULT 0,
  message text NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
  id text PRIMARY KEY,
  workspace_id text NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  actor_id text NOT NULL,
  action text NOT NULL,
  skill_id text,
  rule_id text,
  reason text NOT NULL,
  metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now()
);
