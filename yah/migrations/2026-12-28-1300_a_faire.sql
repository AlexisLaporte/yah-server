-- Les choses à faire entre personnes (yah/todos.py), à part des fils : aucune machine, aucun agent ne lit ces tables. Leurs
-- numéros viennent de la même suite que les fils : un numéro ne désigne qu'une chose.
CREATE TABLE todos (
    id          bigint PRIMARY KEY DEFAULT nextval('yah_seq'),
    title       text NOT NULL CHECK (title <> ''),
    -- Les personnes sont celles que règle l'installation (yah/entry.py) : leur clé, sans table.
    author      text NOT NULL,
    -- Vide : c'est une session qui s'en occupe, ou doit s'en occuper.
    assignee    text,
    due         date,
    -- proposee : demandée à une session, elle attend le geste de celui à qui elles appartiennent.
    status      text NOT NULL CHECK (status IN ('proposee', 'ouverte', 'faite', 'abandonnee')),
    -- La demande ouverte à une session quand il l'a envoyée.
    thread_id   bigint REFERENCES threads (id),
    created_at  timestamptz NOT NULL DEFAULT now(),
    closed_at   timestamptz,
    CHECK ((closed_at IS NOT NULL) = (status IN ('faite', 'abandonnee'))),
    CHECK (status <> 'proposee' OR (assignee IS NULL AND thread_id IS NULL)),
    CHECK (status <> 'ouverte' OR (assignee IS NULL) = (thread_id IS NOT NULL))
);
CREATE INDEX todos_author ON todos (author);
CREATE INDEX todos_assignee ON todos (assignee);

-- Ce qui s'y écrit, et chaque geste.
CREATE TABLE todo_messages (
    id       bigint PRIMARY KEY DEFAULT nextval('yah_seq'),
    todo_id  bigint NOT NULL REFERENCES todos (id),
    author   text NOT NULL,
    kind     text NOT NULL CHECK (kind IN ('message', 'date', 'envoyee', 'prise', 'faite', 'abandonnee', 'rouverte')),
    text     text,
    at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX todo_messages_todo ON todo_messages (todo_id, id);

-- Jusqu'où chacun a lu.
CREATE TABLE todo_reads (
    todo_id    bigint NOT NULL REFERENCES todos (id),
    person     text NOT NULL,
    message_id bigint NOT NULL,
    PRIMARY KEY (todo_id, person)
);
