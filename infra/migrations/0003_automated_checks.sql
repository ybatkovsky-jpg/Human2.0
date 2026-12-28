-- Multi-stage AUTOMATED checks for claims/evidence.
--
-- This table is intentionally separate from the human review table and from
-- evidence_span.verified. Rows here are machine observations only:
-- deterministic citation checks, semantic entailment and an adversarial
-- refutation pass. A human reviewer remains the only authority that may write
-- review / set verified=true.

CREATE TABLE IF NOT EXISTS automated_check (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id uuid REFERENCES run(id) ON DELETE SET NULL,
    claim_id uuid NOT NULL REFERENCES claim(id) ON DELETE CASCADE,
    evidence_id uuid NOT NULL REFERENCES evidence_span(id) ON DELETE CASCADE,
    stage text NOT NULL,
    verdict text NOT NULL,
    confidence text,
    flags text[] NOT NULL DEFAULT '{}',
    reason text,
    details jsonb NOT NULL DEFAULT '{}'::jsonb,
    model_id text,
    prompt_version text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS automated_check_claim_idx
    ON automated_check (claim_id, created_at);
CREATE INDEX IF NOT EXISTS automated_check_evidence_stage_idx
    ON automated_check (evidence_id, stage, created_at DESC);
CREATE INDEX IF NOT EXISTS automated_check_run_idx
    ON automated_check (run_id);

CREATE OR REPLACE VIEW automated_check_latest AS
SELECT DISTINCT ON (evidence_id, stage)
    id, run_id, claim_id, evidence_id, stage, verdict, confidence, flags,
    reason, details, model_id, prompt_version, created_at
FROM automated_check
ORDER BY evidence_id, stage, created_at DESC, id DESC;
