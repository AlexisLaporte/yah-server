-- Ce qui relie des personnes (yah/commons). Rien ici ne vient d'un espace que la personne n'ait envoyé elle-même.
CREATE SEQUENCE commons_seq;

-- Une personne. Tout la désigne par cet identifiant, jamais par celui de sa connexion, qui peut changer.
CREATE TABLE accounts (
    id         bigint PRIMARY KEY DEFAULT nextval('commons_seq'),
    name       text NOT NULL CHECK (name <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    closed_at  timestamptz
);

-- Par quoi elle se connecte : qui l'atteste, et comment il la nomme.
CREATE TABLE identities (
    issuer     text NOT NULL CHECK (issuer <> ''),
    sub        text NOT NULL CHECK (sub <> ''),
    account_id bigint NOT NULL REFERENCES accounts (id),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (issuer, sub)
);

-- Un lien vaut une fois accepté, jusqu'à ce que l'un des deux le coupe. Coupé, il ne se rouvre pas : il s'en demande un neuf.
CREATE TABLE links (
    id          bigint PRIMARY KEY DEFAULT nextval('commons_seq'),
    asker       bigint NOT NULL REFERENCES accounts (id),
    asked       bigint NOT NULL REFERENCES accounts (id),
    asked_at    timestamptz NOT NULL DEFAULT now(),
    accepted_at timestamptz,
    cut_at      timestamptz,
    cut_by      bigint,
    CHECK (asker <> asked),
    CHECK ((cut_at IS NULL) = (cut_by IS NULL)),
    CHECK (cut_by IS NULL OR cut_by IN (asker, asked))
);
CREATE UNIQUE INDEX links_pair ON links (least(asker, asked), greatest(asker, asked)) WHERE cut_at IS NULL;

-- Les rôles que `owner` laisse l'autre nommer. Sans ligne : l'autre ne s'adresse qu'à la personne.
CREATE TABLE openings (
    link_id  bigint NOT NULL REFERENCES links (id),
    owner    bigint NOT NULL REFERENCES accounts (id),
    role_key text NOT NULL CHECK (role_key <> ''),
    PRIMARY KEY (link_id, owner, role_key)
);

CREATE TABLE requests (
    id          bigint PRIMARY KEY DEFAULT nextval('commons_seq'),
    link_id     bigint NOT NULL REFERENCES links (id),
    author      bigint NOT NULL REFERENCES accounts (id),
    -- La session qui la propose ; vide : la personne elle-même.
    author_role text,
    dest        bigint NOT NULL REFERENCES accounts (id),
    -- Le rôle voulu ; vide : la personne.
    dest_role   text,
    title       text NOT NULL CHECK (title <> ''),
    text        text,
    due         date,
    -- a_relire : proposée par une session, elle attend la personne de cette session ; l'autre ne la voit pas.
    -- recue : elle attend la personne à qui elle est adressée. transmise : celle-ci l'a passée à une de ses sessions.
    status      text NOT NULL CHECK (status IN ('a_relire', 'recue', 'transmise', 'faite', 'refusee', 'retiree')),
    -- Le rôle à qui elle est passée, connu de la seule destinataire.
    passed_to   text,
    result      text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    sent_at     timestamptz,
    closed_at   timestamptz,
    CHECK (author <> dest),
    CHECK (status <> 'a_relire' OR (author_role IS NOT NULL AND sent_at IS NULL)),
    CHECK (status NOT IN ('recue', 'transmise', 'faite', 'refusee') OR sent_at IS NOT NULL),
    CHECK ((closed_at IS NOT NULL) = (status IN ('faite', 'refusee', 'retiree'))),
    CHECK (status <> 'transmise' OR passed_to IS NOT NULL)
);
CREATE INDEX requests_author ON requests (author);
CREATE INDEX requests_dest ON requests (dest);
