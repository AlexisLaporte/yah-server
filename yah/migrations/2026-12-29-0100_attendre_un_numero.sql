-- Toute demande en « plus tard » peut en attendre une autre, ou une question posée à la personne (yah/steps.py).
ALTER TABLE threads DROP CONSTRAINT threads_step_check;
ALTER TABLE threads ADD CONSTRAINT threads_step_check CHECK (
    (part_of IS NULL OR (kind = 'demande' AND part_of <> id))
    AND (starts_after IS NULL OR (kind = 'demande' AND starts_after <> id AND queue IS NOT DISTINCT FROM 'later')));
CREATE INDEX threads_awaited ON threads (starts_after) WHERE starts_after IS NOT NULL;
