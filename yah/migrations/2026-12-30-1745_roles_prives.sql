-- Un rôle privé n'existe que pour la personne de l'espace, quel que soit son groupe ; `shown_at` : le jour où il a cessé de l'être, avant lequel rien de lui ne se lit.
ALTER TABLE actors ADD COLUMN is_private boolean NOT NULL DEFAULT false;
ALTER TABLE actors ADD COLUMN shown_at timestamptz;
