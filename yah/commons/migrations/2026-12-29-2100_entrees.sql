-- Inviter une personne dans un groupe par un lien (yah/commons/entries.py). Le lien n'est jamais gardé : son empreinte seule.
CREATE TABLE entries (
    id             bigint PRIMARY KEY DEFAULT nextval('commons_seq'),
    author         bigint NOT NULL REFERENCES accounts (id),
    group_name     text NOT NULL,
    -- Effacée dès que l'invitation est finie, servie ou annulée ; de même ce qui dit qui s'est présenté.
    address        text,
    secret_sha256  bytea NOT NULL UNIQUE,
    made_at        timestamptz NOT NULL DEFAULT now(),
    expires_at     timestamptz NOT NULL,
    cancelled_at   timestamptz,
    -- Qui s'est présenté, prouvé par le service de connexion, avant de choisir son nom.
    issuer         text,
    sub            text,
    arrival_sha256 bytea UNIQUE,
    arrived_at     timestamptz,
    -- Prise par ce compte, puis entrée dans l'espace : deux bases, donc deux temps. Entre les deux, le même compte peut reprendre.
    used_by        bigint REFERENCES accounts (id),
    link_made      bigint REFERENCES links (id),
    device         text,
    entered_at     timestamptz
);
CREATE INDEX entries_author ON entries (author);
-- Une connexion partie d'une invitation.
ALTER TABLE signins ADD COLUMN entry_id bigint REFERENCES entries (id);
