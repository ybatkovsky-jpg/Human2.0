CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS source (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_key text UNIQUE NOT NULL,
    title text NOT NULL,
    authors text[] NOT NULL DEFAULT '{}',
    year int,
    source_type text NOT NULL DEFAULT 'document',
    rights_status text NOT NULL DEFAULT 'unknown',
    rights_basis text,
    source_url text,
    local_path text,
    limitations text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS source_file (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id uuid NOT NULL REFERENCES source(id) ON DELETE RESTRICT,
    path text NOT NULL,
    sha256 text NOT NULL,
    size_bytes bigint NOT NULL CHECK (size_bytes >= 0),
    mime_type text,
    parser text,
    parser_version text,
    page_count int,
    status text NOT NULL DEFAULT 'parsed',
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source_id, sha256)
);

CREATE TABLE IF NOT EXISTS chunk (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    file_id uuid NOT NULL REFERENCES source_file(id) ON DELETE CASCADE,
    ordinal int NOT NULL CHECK (ordinal >= 0),
    text text NOT NULL,
    sha256 text NOT NULL,
    page_start int,
    page_end int,
    char_start bigint,
    char_end bigint,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (file_id, ordinal)
);

-- Combined Russian + English lexical index. pgvector is used for semantic search.
ALTER TABLE chunk
    ADD COLUMN IF NOT EXISTS tsv tsvector GENERATED ALWAYS AS (
        to_tsvector('russian', coalesce(text, '')) ||
        to_tsvector('english', coalesce(text, ''))
    ) STORED;
CREATE INDEX IF NOT EXISTS chunk_tsv_gin ON chunk USING gin (tsv);

CREATE TABLE IF NOT EXISTS chunk_embedding (
    chunk_id uuid NOT NULL REFERENCES chunk(id) ON DELETE CASCADE,
    model_id text NOT NULL,
    dims int NOT NULL CHECK (dims > 0),
    embedding vector NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (chunk_id, model_id)
);

CREATE TABLE IF NOT EXISTS run (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind text NOT NULL,
    status text NOT NULL,
    model_id text,
    prompt_version text,
    params jsonb NOT NULL DEFAULT '{}'::jsonb,
    inputs_hash text,
    metrics jsonb NOT NULL DEFAULT '{}'::jsonb,
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz
);

CREATE TABLE IF NOT EXISTS claim (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    text text NOT NULL,
    claim_type text NOT NULL DEFAULT 'unknown',
    confidence text NOT NULL DEFAULT 'U' CHECK (confidence IN ('A', 'B', 'C', 'D', 'U')),
    scope text,
    conditions text,
    status text NOT NULL DEFAULT 'candidate'
        CHECK (status IN ('candidate', 'supported', 'contradicted', 'unclear', 'rejected')),
    hypothesis_ids text[] NOT NULL DEFAULT '{}',
    created_by text,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS evidence_span (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    claim_id uuid NOT NULL REFERENCES claim(id) ON DELETE CASCADE,
    chunk_id uuid REFERENCES chunk(id) ON DELETE SET NULL,
    relation text NOT NULL CHECK (relation IN ('support', 'contradict', 'ambiguous')),
    quote text NOT NULL,
    quote_sha256 text NOT NULL,
    page int,
    section text,
    char_start bigint,
    char_end bigint,
    verified boolean NOT NULL DEFAULT false,
    verifier text,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS evidence_span_claim_idx ON evidence_span (claim_id);
CREATE INDEX IF NOT EXISTS evidence_span_chunk_idx ON evidence_span (chunk_id);

CREATE TABLE IF NOT EXISTS review (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    claim_id uuid NOT NULL REFERENCES claim(id) ON DELETE CASCADE,
    reviewer text NOT NULL,
    verdict text NOT NULL,
    notes text,
    reviewed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS review_claim_idx ON review (claim_id);
