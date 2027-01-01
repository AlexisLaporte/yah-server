-- L'invitation qu'une personne donne à une autre : un code à usage unique, dont le service ne garde que l'empreinte. Une seule à la fois.
CREATE TABLE invitations (
    author      bigint PRIMARY KEY REFERENCES accounts (id),
    code_sha256 bytea NOT NULL UNIQUE,
    expires_at  timestamptz NOT NULL
);
