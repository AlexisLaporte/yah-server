-- Les clés des machines (yah/keys.py) : la machine garde la sienne, yah n'en a que la moitié publique et rend des jetons courts.
-- Une machine inscrite ainsi n'a plus de jeton durable.
ALTER TABLE machines ALTER COLUMN token_sha256 DROP NOT NULL;
ALTER TABLE machines ADD CHECK (role_key IS NULL OR token_sha256 IS NOT NULL);

-- Les demandes d'inscription, le temps que la personne en approuve une.
CREATE TABLE machine_enrolments (
    id          bigint PRIMARY KEY DEFAULT nextval('yah_seq'),
    machine     text NOT NULL,
    public_key  bytea NOT NULL CHECK (length(public_key) = 32),
    code_sha256 bytea NOT NULL UNIQUE,
    address     text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    expires_at  timestamptz NOT NULL
);

-- Une clé approuvée. Remplacée ou révoquée, elle reste : l'historique distingue l'ancienne de la nouvelle.
CREATE TABLE machine_keys (
    id          bigint PRIMARY KEY DEFAULT nextval('yah_seq'),
    machine     text NOT NULL REFERENCES machines (name),
    public_key  bytea NOT NULL UNIQUE CHECK (length(public_key) = 32),
    approved_by text NOT NULL,
    approved_at timestamptz NOT NULL DEFAULT now(),
    -- Son dernier jeton : trop ancien, la machine est suspendue.
    last_at     timestamptz NOT NULL DEFAULT now(),
    -- Les réseaux d'où elle parle, et eux seuls ; vide : de partout.
    pinned      text[] NOT NULL DEFAULT '{}',
    revoked_at  timestamptz
);
CREATE UNIQUE INDEX machine_keys_active ON machine_keys (machine) WHERE revoked_at IS NULL;

CREATE TABLE machine_tokens (
    token_sha256 bytea PRIMARY KEY,
    key_id       bigint NOT NULL REFERENCES machine_keys (id),
    expires_at   timestamptz NOT NULL
);
CREATE INDEX machine_tokens_key ON machine_tokens (key_id);

-- Les demandes de jeton déjà vues, en base : un redémarrage n'en laisse pas repasser une.
CREATE TABLE machine_assertions (
    key_id     bigint NOT NULL REFERENCES machine_keys (id),
    jti        text NOT NULL,
    expires_at timestamptz NOT NULL,
    PRIMARY KEY (key_id, jti)
);

CREATE TABLE machine_networks (
    key_id   bigint NOT NULL REFERENCES machine_keys (id),
    network  text NOT NULL,
    first_at timestamptz NOT NULL DEFAULT now(),
    last_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (key_id, network)
);

-- Ce que la personne doit savoir d'une machine. Seule la personne le clôt.
CREATE TABLE machine_alerts (
    id        bigint PRIMARY KEY DEFAULT nextval('yah_seq'),
    key_id    bigint NOT NULL REFERENCES machine_keys (id),
    -- reseau : un réseau nouveau ; ensemble : deux réseaux dans la même heure ; refuse : hors de ses réseaux.
    kind      text NOT NULL CHECK (kind IN ('reseau', 'ensemble', 'refuse')),
    network   text NOT NULL,
    at        timestamptz NOT NULL DEFAULT now(),
    closed_at timestamptz
);
CREATE INDEX machine_alerts_open ON machine_alerts (key_id) WHERE closed_at IS NULL;
