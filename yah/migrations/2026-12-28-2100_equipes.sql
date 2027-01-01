-- Une équipe : un nom, et un chef. Ses rôles sont ceux dont il est le manager (actors.manager_key) ; elle est rangée sous l'équipe de son chef.
-- `id` ne change pas quand elle change de nom ou de chef. Les équipes déjà là prennent un nom au démarrage du service (yah/teams.py, fill).
CREATE TABLE teams (
    id       bigint PRIMARY KEY DEFAULT nextval('yah_seq'),
    name     text NOT NULL CHECK (name <> ''),
    lead_key text NOT NULL UNIQUE REFERENCES actors (name_key)
);
CREATE UNIQUE INDEX teams_name ON teams (lower(name));

-- L'équipe où un rôle intervient, en plus de la sienne.
ALTER TABLE actors ADD COLUMN helps bigint REFERENCES teams (id);
ALTER TABLE actor_history ADD COLUMN helps bigint;
