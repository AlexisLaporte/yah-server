-- La base de yah. Les notions sont dans docs/modele.md.

-- Un seul compteur pour tout ce qui change : les clients comparent un nombre.
CREATE SEQUENCE yah_seq;

-- Les projets et les acteurs (les rôles, et la personne). L'organigramme se déduit du manager de chaque rôle.
-- L'état en vigueur est dans projects et actors, chaque version dans leur historique.
CREATE TABLE projects (
    name           text PRIMARY KEY CHECK (name <> '_'),
    status         text NOT NULL CHECK (status IN ('active', 'archived')),
    folder         text,
    version        integer NOT NULL CHECK (version > 0),
    seq            bigint NOT NULL UNIQUE DEFAULT nextval('yah_seq'),
    author_machine text NOT NULL,
    author_role    text,
    author_session text,
    author_surface text,
    at             timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE project_history (
    name           text NOT NULL REFERENCES projects (name),
    version        integer NOT NULL,
    status         text NOT NULL,
    folder         text,
    author_machine text NOT NULL,
    author_role    text,
    author_session text,
    author_surface text,
    at             timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (name, version)
);

CREATE TABLE actors (
    name_key       text PRIMARY KEY,
    name           text NOT NULL,
    kind           text NOT NULL DEFAULT 'role' CHECK (kind IN ('role', 'person')),
    group_name     text REFERENCES projects (name),
    manager_key    text REFERENCES actors (name_key) CHECK (manager_key <> name_key),
    rank           bigint NOT NULL,
    status         text NOT NULL CHECK (status IN ('active', 'archived')),
    version        integer NOT NULL CHECK (version > 0),
    seq            bigint NOT NULL UNIQUE DEFAULT nextval('yah_seq'),
    author_machine text NOT NULL,
    author_role    text,
    author_session text,
    author_surface text,
    at             timestamptz NOT NULL DEFAULT now(),
    CHECK (kind = 'role' OR (group_name IS NULL AND manager_key IS NULL))
);

CREATE TABLE actor_history (
    name_key       text NOT NULL REFERENCES actors (name_key),
    version        integer NOT NULL,
    group_name     text,
    manager_key    text,
    rank           bigint NOT NULL,
    status         text NOT NULL,
    author_machine text NOT NULL,
    author_role    text,
    author_session text,
    author_surface text,
    at             timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (name_key, version)
);

INSERT INTO actors (name_key, name, kind, rank, status, version, author_machine, author_surface)
VALUES ('personne', 'personne', 'person', 0, 'active', 1, 'yah', 'conversion');

-- Une machine et l'empreinte de son jeton (jamais le jeton). Avec un rôle, c'est un agent : son jeton ne tient que
-- ce rôle, et n'ouvre que /mcp (yah/auth.py).
CREATE TABLE machines (
    name         text PRIMARY KEY,
    token_sha256 bytea NOT NULL UNIQUE,
    created_at   timestamptz NOT NULL DEFAULT now(),
    revoked_at   timestamptz,
    role_key     text REFERENCES actors (name_key)
);

-- Un groupe réservé à une machine : depuis toute autre (sauf la page d'édition de la personne), yah refuse d'en écrire
-- un texte et d'agir au nom d'un de ses rôles, et le courrier de ses rôles ne va qu'à cette machine. Posée et levée
-- seulement par `yah group` sur le serveur : le service ne fait que la lire.
CREATE TABLE group_reservations (
    group_name text PRIMARY KEY CHECK (group_name <> '_'),
    machine    text NOT NULL REFERENCES machines (name),
    at         timestamptz NOT NULL DEFAULT now()
);

-- Les textes, en ajout seul : chaque écriture est une version. kind : « brief » et « chantier » (l'en cours) d'un
-- projet, « role » (la fiche d'un rôle, seul genre du groupe « _ », celui des rôles transverses).
CREATE TABLE documents (
    group_name     text NOT NULL,
    kind           text NOT NULL CHECK (kind IN ('brief', 'chantier', 'role')),
    version        integer NOT NULL CHECK (version > 0),
    seq            bigint NOT NULL UNIQUE DEFAULT nextval('yah_seq'),
    body           text,
    deleted        boolean NOT NULL DEFAULT false,
    author_machine text NOT NULL,
    author_role    text,
    author_session text NOT NULL,
    at             timestamptz NOT NULL DEFAULT now(),
    name           text NOT NULL DEFAULT '',
    name_key       text NOT NULL DEFAULT '',
    PRIMARY KEY (group_name, kind, name_key, version),
    CHECK (deleted = (body IS NULL)),
    CONSTRAINT documents_name_check CHECK ((kind = 'role') = (name_key <> '') AND (name = '') = (name_key = '')),
    CONSTRAINT documents_transverse_check CHECK (group_name <> '_' OR kind = 'role')
);
CREATE INDEX documents_role ON documents (name_key, version) WHERE kind = 'role';

-- La dernière liste des sessions publiée par chaque machine, et la version du mod sur son disque.
CREATE TABLE session_snapshots (
    machine      text PRIMARY KEY REFERENCES machines (name),
    seq          bigint NOT NULL DEFAULT nextval('yah_seq'),
    published_at timestamptz NOT NULL DEFAULT now(),
    sessions     jsonb NOT NULL,
    mod          text CHECK (mod ~ '^[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}$')
);

-- Les fils : un seul objet pour les messages et les demandes.
CREATE TABLE threads (
    -- Celui de son premier message : un numéro de message désigne toujours son fil.
    id           bigint PRIMARY KEY,
    seq          bigint NOT NULL UNIQUE DEFAULT nextval('yah_seq'),
    version      integer NOT NULL DEFAULT 1 CHECK (version > 0),
    kind         text NOT NULL CHECK (kind IN ('info', 'demande')),
    -- Sans auteur, ou sans destinataire : une session sans rôle.
    author_key   text REFERENCES actors (name_key),
    channel      text NOT NULL CHECK (channel IN ('session', 'page', 'bandeau', 'connecteur', 'invite')),
    dest_kind    text CHECK (dest_kind IN ('actor', 'group', 'all')),
    dest_key     text REFERENCES actors (name_key),
    dest_group   text REFERENCES projects (name),
    assignee_key text REFERENCES actors (name_key),
    subject      text NOT NULL CHECK (subject <> ''),
    status       text CHECK (status IN ('ouverte', 'faite', 'abandonnee')),
    queue        text CHECK (queue IN ('now', 'later')),
    rank         bigint,
    priority     text CHECK (priority IN ('P1', 'P2', 'P3')),
    blocking     boolean NOT NULL DEFAULT false,
    due          date,
    ref          text,
    owner        text,
    options      jsonb,
    about        text,
    -- Le rôle et le numéro d'une tâche reprise d'une ancienne liste.
    task_role    text,
    task_id      integer,
    created_at   timestamptz NOT NULL DEFAULT now(),
    changed_at   timestamptz NOT NULL DEFAULT now(),
    closed_at    timestamptz,
    -- L'étoile : une demande à laquelle la personne tient, et qu'elle seule retire (yah/gestures.py, star).
    starred      boolean NOT NULL DEFAULT false,
    -- Les jours où une demande ouverte revient d'elle-même en tête de « maintenant » (yah/recall.py), triés, sans doublon.
    reminders    date[] NOT NULL DEFAULT '{}',
    CHECK ((dest_kind IS NOT DISTINCT FROM 'actor') = (dest_key IS NOT NULL)),
    CHECK ((dest_kind IS NOT DISTINCT FROM 'group') = (dest_group IS NOT NULL)),
    CHECK ((kind = 'demande') = (assignee_key IS NOT NULL)),
    CHECK ((kind = 'demande') = (status IS NOT NULL)),
    CHECK (kind = 'demande' OR (priority IS NULL AND NOT blocking AND due IS NULL AND ref IS NULL AND owner IS NULL
                                AND options IS NULL AND about IS NULL)),
    CHECK ((status IN ('faite', 'abandonnee')) IS NOT DISTINCT FROM (closed_at IS NOT NULL) OR kind = 'info'),
    CHECK (kind = 'demande' OR closed_at IS NULL),
    CHECK ((queue IS NULL) = (rank IS NULL)),
    CHECK (queue IS NULL OR (status = 'ouverte' AND owner IS NULL)),
    CHECK ((task_role IS NULL) = (task_id IS NULL)),
    CHECK (kind = 'demande' OR NOT starred),
    CONSTRAINT threads_reminders_check CHECK (reminders = '{}' OR status IS NOT DISTINCT FROM 'ouverte'),
    UNIQUE (task_role, task_id)
);
CREATE INDEX threads_assignee ON threads (assignee_key, status);
CREATE INDEX threads_author ON threads (author_key, status);
-- La clé de sujet : une seule demande ouverte du même auteur au même porteur sur le même sujet.
CREATE UNIQUE INDEX threads_open_about ON threads (author_key, assignee_key, about)
    WHERE about IS NOT NULL AND status = 'ouverte';

-- Les messages et les gestes, en ajout seul, dans l'ordre de leur numéro.
CREATE TABLE thread_messages (
    id         bigint PRIMARY KEY DEFAULT nextval('yah_seq'),
    thread_id  bigint NOT NULL REFERENCES threads (id),
    kind       text NOT NULL CHECK (kind IN ('message', 'passee', 'rangee', 'faite', 'abandonnee', 'rouverte')),
    author_key text REFERENCES actors (name_key),
    -- « rappel », « conversion » : ce que yah écrit lui-même, sans auteur, le jour d'un rappel ou en reprenant une
    -- ancienne donnée.
    channel    text NOT NULL,
    machine    text,
    session    text,
    text       text,
    choice     integer,
    -- passee : {from, to} ; rangee : {queue, reminder}.
    detail     jsonb,
    at         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT thread_messages_channel_check
        CHECK (channel IN ('session', 'page', 'bandeau', 'connecteur', 'invite')
               OR (channel IN ('conversion', 'rappel') AND author_key IS NULL))
);
CREATE INDEX thread_messages_thread ON thread_messages (thread_id, id);

-- Une ligne par participant : l'auteur, les destinataires, les porteurs, qui y écrit. `message_id` : le dernier message
-- lu (0 : aucun).
CREATE TABLE thread_reads (
    thread_id  bigint NOT NULL REFERENCES threads (id),
    actor_key  text NOT NULL REFERENCES actors (name_key),
    message_id bigint NOT NULL DEFAULT 0,
    at         timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (thread_id, actor_key)
);
CREATE INDEX thread_reads_actor ON thread_reads (actor_key);

-- L'historique (yah/history.py) : le parcourir par date, le chercher par mots.
-- Les mots d'un texte, sans accent ni casse, en français. yah/history.py plie les mots cherchés de la même façon.
CREATE FUNCTION search_words(text) RETURNS tsvector LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
    SELECT to_tsvector('pg_catalog.french'::regconfig, lower(translate($1,
        'àâäáãåçéèêëíìîïñóòôöõúùûüýÿÀÂÄÁÃÅÇÉÈÊËÍÌÎÏÑÓÒÔÖÕÚÙÛÜÝŸ/_',
        'aaaaaaceeeeiiiinooooouuuuyyaaaaaaceeeeiiiinooooouuuuyy  ')))
$$;
GRANT EXECUTE ON FUNCTION search_words(text) TO PUBLIC;

CREATE INDEX threads_words ON threads USING gin (search_words(subject));
CREATE INDEX thread_messages_words ON thread_messages USING gin (search_words(text));
CREATE INDEX threads_past ON threads ((coalesce(closed_at, created_at)) DESC, id DESC)
    WHERE kind = 'info' OR closed_at IS NOT NULL;

-- La remise : le mode par défaut, par groupe et par rôle, et la pause. Une seule ligne, écrite par la personne (page
-- /boite) ou par l'administration (yah delivery).
CREATE TABLE delivery (
    id        boolean PRIMARY KEY DEFAULT true CHECK (id),
    version   integer NOT NULL,
    settings  jsonb NOT NULL,
    paused_at timestamptz,
    paused_by text,
    author    text NOT NULL,
    at        timestamptz NOT NULL DEFAULT now(),
    CHECK ((paused_at IS NULL) = (paused_by IS NULL))
);
INSERT INTO delivery (version, settings, author)
VALUES (1, '{"default": {"mode": "remis", "announceFor": 30}, "groups": {}, "roles": {}}', 'migration');

-- Les clés d'idempotence : une seconde requête avec la même clé, de la même machine, dans les 24 h, rend la même réponse
-- sans refaire l'écriture.
CREATE TABLE idempotency_keys (
    machine      text NOT NULL REFERENCES machines (name),
    key          uuid NOT NULL,
    request_hash bytea NOT NULL,
    response     jsonb NOT NULL,
    at           timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (machine, key)
);
CREATE INDEX idempotency_keys_at ON idempotency_keys (at);

-- Les appareils de la personne inscrits aux notifications (Web Push) : le point d'envoi chez le service de notification
-- du navigateur et les clés de chiffrement de l'appareil.
CREATE TABLE push_subscriptions (
    endpoint     text PRIMARY KEY CHECK (endpoint ~ '^https://' AND length(endpoint) <= 2048),
    p256dh       text NOT NULL CHECK (length(p256dh) BETWEEN 1 AND 200),
    auth         text NOT NULL CHECK (length(auth) BETWEEN 1 AND 100),
    person       text NOT NULL,
    label        text CHECK (length(label) <= 200),
    created_at   timestamptz NOT NULL DEFAULT now(),
    last_sent_at timestamptz,
    last_error   text
);

-- Les connexions ouvertes de la personne, quand l'entrée est un mot de passe (yah/entry.py) : une ligne par navigateur
-- connecté, retirée quand elle se déconnecte. `password_key` dit sous quel mot de passe elle a été ouverte : le changer
-- les ferme toutes. Jamais le cookie, seulement son empreinte.
CREATE TABLE logins (
    token_sha256   bytea PRIMARY KEY CHECK (octet_length(token_sha256) = 32),
    password_key   bytea NOT NULL,
    at             timestamptz NOT NULL DEFAULT now(),
    expires_at     timestamptz NOT NULL
);
