-- Les étapes d'une demande (yah/steps.py) : une étape est une demande ordinaire, avec le numéro de son ensemble.
ALTER TABLE threads ADD COLUMN part_of bigint REFERENCES threads (id);
-- L'étape qu'elle attend pour démarrer ; vide dès qu'elle a démarré.
ALTER TABLE threads ADD COLUMN starts_after bigint REFERENCES threads (id);
ALTER TABLE threads ADD CONSTRAINT threads_step_check CHECK (
    (part_of IS NULL OR (kind = 'demande' AND part_of <> id))
    AND (starts_after IS NULL OR (part_of IS NOT NULL AND starts_after <> id AND queue IS NOT DISTINCT FROM 'later')));
CREATE INDEX threads_steps ON threads (part_of) WHERE part_of IS NOT NULL;

-- « etapes » : ce que yah écrit lui-même quand les étapes d'une demande avancent.
ALTER TABLE thread_messages DROP CONSTRAINT thread_messages_channel_check;
ALTER TABLE thread_messages ADD CONSTRAINT thread_messages_channel_check
    CHECK (channel IN ('session', 'page', 'bandeau', 'connecteur', 'invite')
           OR (channel IN ('conversion', 'rappel', 'etapes') AND author_key IS NULL));
