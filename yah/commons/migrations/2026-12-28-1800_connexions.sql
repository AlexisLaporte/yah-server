-- Les connexions des personnes par le service de connexion (yah/commons/signin.py). yah ne garde que des empreintes.

-- Une connexion commencée, le temps d'aller au service et d'en revenir. Elle ne sert qu'une fois.
CREATE TABLE signins (
    state_sha256 bytea PRIMARY KEY,
    nonce        text NOT NULL,
    verifier     text NOT NULL,
    target       text NOT NULL,
    expires_at   timestamptz NOT NULL
);

-- Une connexion ouverte. authenticated_at : quand la personne a prouvé qui elle est, selon le service.
CREATE TABLE sittings (
    token_sha256     bytea PRIMARY KEY,
    account_id       bigint NOT NULL REFERENCES accounts (id),
    authenticated_at timestamptz NOT NULL,
    opened_at        timestamptz NOT NULL DEFAULT now(),
    expires_at       timestamptz NOT NULL
);
CREATE INDEX sittings_account ON sittings (account_id);
