-- Les projets que des personnes partagent (yah/commons/shared.py). Celle qui le crée y ajoute des personnes à qui elle est liée.
CREATE TABLE projects (
    id         bigint PRIMARY KEY DEFAULT nextval('commons_seq'),
    name       text NOT NULL CHECK (name <> ''),
    author     bigint NOT NULL REFERENCES accounts (id),
    created_at timestamptz NOT NULL DEFAULT now(),
    closed_at  timestamptz
);

CREATE TABLE members (
    project_id bigint NOT NULL REFERENCES projects (id),
    account_id bigint NOT NULL REFERENCES accounts (id),
    joined_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (project_id, account_id)
);
CREATE INDEX members_account ON members (account_id);

-- Les rôles qu'une personne fait entrer dans le projet : tous ses membres voient leur nom, et peuvent leur destiner une tâche.
CREATE TABLE seats (
    project_id bigint NOT NULL,
    account_id bigint NOT NULL,
    role_key   text NOT NULL CHECK (role_key <> ''),
    PRIMARY KEY (project_id, account_id, role_key),
    FOREIGN KEY (project_id, account_id) REFERENCES members ON DELETE CASCADE
);

CREATE TABLE project_tasks (
    id           bigint PRIMARY KEY DEFAULT nextval('commons_seq'),
    project_id   bigint NOT NULL REFERENCES projects (id),
    title        text NOT NULL CHECK (title <> ''),
    text         text,
    author       bigint NOT NULL REFERENCES accounts (id),
    -- La session qui l'a écrite ; vide : la personne elle-même.
    author_role  text,
    carrier      bigint NOT NULL REFERENCES accounts (id),
    -- La session de `carrier` qui la porte ; vide : la personne elle-même.
    carrier_role text,
    due          date,
    status       text NOT NULL DEFAULT 'a_faire' CHECK (status IN ('a_faire', 'en_cours', 'en_attente', 'faite', 'refusee', 'retiree')),
    -- Ce qu'elle attend, en une ligne.
    waits_for    text,
    result       text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    closed_at    timestamptz,
    -- Quand la personne de la session qui la porte la lui a confiée ; vide : la session ne la voit pas.
    handed_at    timestamptz,
    CHECK ((closed_at IS NOT NULL) = (status IN ('faite', 'refusee', 'retiree'))),
    CHECK ((status = 'en_attente') = (waits_for IS NOT NULL))
);
CREATE INDEX project_tasks_project ON project_tasks (project_id);
