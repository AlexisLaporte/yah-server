-- Un humain dans un groupe (yah/humans.py) : un acteur de plus, qui a son propre compte et n'est ni un rôle, ni la personne de cet espace.
ALTER TABLE actors DROP CONSTRAINT actors_kind_check;
ALTER TABLE actors ADD CONSTRAINT actors_kind_check CHECK (kind IN ('role', 'person', 'human'));

-- Dans quels groupes il est, et depuis quel message : il ne lit rien d'écrit avant. `link` est le lien entre les deux comptes ce jour-là : un lien
-- coupé puis refait n'ouvre rien.
CREATE TABLE humans (
    actor_key  text NOT NULL REFERENCES actors (name_key),
    group_name text NOT NULL REFERENCES projects (name),
    account    bigint NOT NULL,
    link       bigint NOT NULL,
    since      bigint NOT NULL,
    added_at   timestamptz NOT NULL DEFAULT now(),
    left_at    timestamptz,
    PRIMARY KEY (actor_key, group_name)
);
CREATE INDEX humans_account ON humans (account) WHERE left_at IS NULL;

-- Le groupe d'une demande qu'un humain porte ou écrit : il peut être dans plusieurs.
ALTER TABLE threads ADD COLUMN human_group text REFERENCES projects (name);

-- « membre » : ce qu'un humain d'un groupe écrit, depuis son compte.
ALTER TABLE threads DROP CONSTRAINT threads_channel_check;
ALTER TABLE threads ADD CONSTRAINT threads_channel_check CHECK (channel IN ('session', 'page', 'bandeau', 'connecteur', 'invite', 'membre'));
ALTER TABLE thread_messages DROP CONSTRAINT thread_messages_channel_check;
ALTER TABLE thread_messages ADD CONSTRAINT thread_messages_channel_check
    CHECK (channel IN ('session', 'page', 'bandeau', 'connecteur', 'invite', 'membre')
           OR (channel IN ('conversion', 'rappel', 'etapes') AND author_key IS NULL));
