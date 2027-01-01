-- Une tâche ouverte seule à une personne qui n'est pas dans le groupe : elle lit la demande et ce qui suit son arrivée, et rien d'autre (alone.py).
CREATE TABLE task_guests (
    thread_id bigint NOT NULL REFERENCES threads (id),
    actor_key text NOT NULL REFERENCES actors (name_key),
    account   bigint NOT NULL,
    link      bigint NOT NULL,
    since     bigint NOT NULL,
    added_at  timestamptz NOT NULL DEFAULT now(),
    left_at   timestamptz,
    PRIMARY KEY (thread_id, actor_key)
);
CREATE INDEX task_guests_account ON task_guests (account) WHERE left_at IS NULL;
