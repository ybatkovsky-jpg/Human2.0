-- Idempotent claim extraction: stable fingerprints for claims and evidence.
--
-- claim.text_sha256 is the SHA-256 of whitespace-normalized claim text.
-- The same assertion extracted again (same wording) reuses the existing claim
-- row instead of creating a duplicate. Claims without a fingerprint (manual or
-- future tools that choose not to set it) remain allowed: NULLs are distinct
-- in the unique index.
--
-- evidence_span identity is (claim, chunk, normalized quote, relation). The
-- same quote attached to the same claim from the same chunk is never stored
-- twice. Multiple chunks/quotes can still support one claim.

ALTER TABLE claim
    ADD COLUMN IF NOT EXISTS text_sha256 text;

UPDATE claim
SET text_sha256 = encode(
        sha256(convert_to(regexp_replace(btrim(text), '\s+', ' ', 'g'), 'UTF8')),
        'hex'
    )
WHERE text_sha256 IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS claim_text_sha256_uq
    ON claim (text_sha256);

CREATE UNIQUE INDEX IF NOT EXISTS evidence_span_identity_uq
    ON evidence_span (claim_id, chunk_id, quote_sha256, relation);
