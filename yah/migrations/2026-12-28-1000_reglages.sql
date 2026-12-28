-- Les règles que la personne change sur le site (yah/preferences.py), en ajout seul : la dernière version vaut.
-- Aucune ligne : les valeurs de départ, dans le code.
CREATE TABLE preferences (
    version        integer PRIMARY KEY CHECK (version > 0),
    rules          jsonb NOT NULL,
    author_machine text NOT NULL,
    author_role    text,
    author_session text,
    author_surface text,
    at             timestamptz NOT NULL DEFAULT now()
);
