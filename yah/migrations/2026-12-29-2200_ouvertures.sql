-- Ce que la personne demande d'ouvrir depuis sa page (yah/openings.py) : un rôle, chez la machine où il a tourné en dernier.
-- `refusal` : un code d'openings.REFUSALS, jamais un texte de la machine.
CREATE TABLE openings (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    seq        bigint NOT NULL DEFAULT nextval('yah_seq'),
    role_key   text NOT NULL REFERENCES actors (name_key),
    machine    text NOT NULL,
    asked_by   text NOT NULL,
    asked_at   timestamptz NOT NULL DEFAULT now(),
    taken_at   timestamptz,
    refusal    text
);
CREATE INDEX openings_role ON openings (role_key, id);
CREATE INDEX openings_waiting ON openings (machine) WHERE taken_at IS NULL;
