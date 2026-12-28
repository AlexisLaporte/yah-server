-- La dernière fois qu'une session a quitté ce rôle pour un autre, ou pour aucun (yah/departures.py).
CREATE TABLE role_departures (
    role_key text PRIMARY KEY REFERENCES actors (name_key),
    machine  text NOT NULL,
    sid      text NOT NULL,
    at       timestamptz NOT NULL DEFAULT now()
);
