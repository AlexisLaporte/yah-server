-- L'état du programme qui envoie le direct d'une machine, tel qu'elle le dit en publiant ses sessions ; vide : elle ne le dit pas.
ALTER TABLE session_snapshots ADD COLUMN live jsonb;
