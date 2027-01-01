-- Les personnes qui observent un groupe : elles le lisent sans y écrire (members.py). Une table à part de « humans » : un yah plus ancien ne la connaît pas,
-- et leur ferme le groupe, au lieu de les y laisser écrire.
CREATE TABLE observers (
    actor_key  text NOT NULL REFERENCES actors (name_key),
    group_name text NOT NULL REFERENCES projects (name),
    account    bigint NOT NULL,
    link       bigint NOT NULL,
    since      bigint NOT NULL,
    added_at   timestamptz NOT NULL DEFAULT now(),
    left_at    timestamptz,
    PRIMARY KEY (actor_key, group_name)
);
CREATE INDEX observers_account ON observers (account) WHERE left_at IS NULL;
