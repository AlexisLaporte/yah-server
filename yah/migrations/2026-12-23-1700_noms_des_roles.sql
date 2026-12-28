-- Renommer un rôle (yah/names.py) : actors.name_key est son identifiant, et ne change plus ; son nom change.
-- Un rôle renommé a ici tous ses noms : chacun mène à lui, et aucun autre rôle ne les reprend.
CREATE TABLE actor_names (
    name_key  text PRIMARY KEY,
    actor_key text NOT NULL REFERENCES actors (name_key),
    name      text NOT NULL,
    rank      bigint GENERATED ALWAYS AS IDENTITY,
    at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX actor_names_actor ON actor_names (actor_key);

-- Le nom qu'il portait à cette version ; vide pour les versions d'avant. Pas « name » : le code en ligne pendant la
-- migration lit h.* à côté de actors.name, et deux « name » lui font refuser la requête.
ALTER TABLE actor_history ADD COLUMN label text;
