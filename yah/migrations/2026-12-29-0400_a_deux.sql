-- Une demande à deux (yah/turns.py) : un humain et un agent la portent. `assignee_key` est celui dont c'est le tour, `partner_key` l'autre.
ALTER TABLE threads ADD COLUMN partner_key text REFERENCES actors (name_key);
CREATE INDEX threads_partner ON threads (partner_key) WHERE partner_key IS NOT NULL;
