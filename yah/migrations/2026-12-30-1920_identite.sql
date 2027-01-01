-- L'identifiant de cette organisation : tiré une fois, jamais changé, même renommée ou servie à une autre adresse. Une base restaurée garde le sien.
CREATE TABLE identity (
    row_id boolean PRIMARY KEY DEFAULT true CHECK (row_id),
    id     uuid NOT NULL DEFAULT gen_random_uuid()
);
INSERT INTO identity DEFAULT VALUES;
