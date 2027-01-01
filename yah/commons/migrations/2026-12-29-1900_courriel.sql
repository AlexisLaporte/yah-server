-- Le récapitulatif par e-mail (yah/post.py). Sans adresse, ou arrêté par la personne : rien ne part.
CREATE TABLE mailings (
    account_id bigint PRIMARY KEY REFERENCES accounts (id),
    -- Celle de son compte de connexion, à sa dernière connexion.
    address    text CHECK (address <> ''),
    stopped_at timestamptz,
    -- Le dernier passage, qu'il ait eu quelque chose à dire ou non : un seul par heure.
    tried_at   timestamptz
);

-- Jusqu'où chaque compte a été prévenu, dans chaque espace où il lit : le sien (group_name vide), et chaque groupe où un autre l'a fait entrer.
CREATE TABLE mail_marks (
    account_id bigint NOT NULL REFERENCES accounts (id),
    owner      bigint NOT NULL REFERENCES accounts (id),
    group_name text NOT NULL,
    upto       bigint NOT NULL,
    PRIMARY KEY (account_id, owner, group_name)
);
