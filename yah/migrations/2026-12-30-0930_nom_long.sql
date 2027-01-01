-- Le nom long d'un rôle, pour l'affichage seulement ; vide : aucun. On lui écrit toujours par son nom.
ALTER TABLE actors ADD COLUMN long_name text;
