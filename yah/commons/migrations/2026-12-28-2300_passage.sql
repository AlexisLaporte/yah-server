-- Passer une demande à un rôle s'écrit dans deux bases : l'intention ici, la demande dans l'espace, puis cette date. Sans elle, le geste est à refaire.
ALTER TABLE requests ADD COLUMN handed_at timestamptz;
UPDATE requests SET handed_at = now() WHERE passed_to IS NOT NULL;
