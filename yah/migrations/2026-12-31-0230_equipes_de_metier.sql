-- Une équipe de métier réunit des rôles de plusieurs missions : son chef tient leur façon de travailler, sans lire leurs tâches.
ALTER TABLE teams ADD COLUMN is_craft boolean NOT NULL DEFAULT false;
