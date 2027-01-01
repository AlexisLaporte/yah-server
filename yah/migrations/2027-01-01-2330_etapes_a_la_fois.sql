-- Une demande faite à toute une équipe : combien de ses étapes avancent à la fois ; vide, chacune suit ce qu'elle attend.
ALTER TABLE threads ADD COLUMN at_once integer CHECK (at_once > 0);
