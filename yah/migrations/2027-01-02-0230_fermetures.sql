-- Ce que le chef d'une équipe demande de fermer (yah/closings.py) : la dernière demande de chaque rôle, et la session visée.
-- `refusal` : un code de closings.REFUSALS, jamais un texte de la machine.
CREATE TABLE closings (
    role_key   text PRIMARY KEY REFERENCES actors (name_key),
    id         bigint NOT NULL UNIQUE DEFAULT nextval('yah_seq'),
    machine    text NOT NULL,
    sid        text NOT NULL,
    asked_by   text NOT NULL,
    asked_at   timestamptz NOT NULL DEFAULT now(),
    taken_at   timestamptz,
    refusal    text
);
