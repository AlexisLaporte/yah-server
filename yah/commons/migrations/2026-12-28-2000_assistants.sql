-- Les assistants que chacun laisse lire et écrire ses choses à faire (yah/commons/assistants.py). Sans ligne, rien : un jeton, même valable, est refusé.
CREATE TABLE assistants (
    account_id bigint NOT NULL REFERENCES accounts (id),
    client_id  text NOT NULL CHECK (client_id <> ''),
    opened_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, client_id)
);
