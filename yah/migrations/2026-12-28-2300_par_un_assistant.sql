-- Ce qu'un assistant de la personne a écrit pour elle se lit comme tel (yah/assistant.py).
ALTER TABLE todos ADD COLUMN by_assistant boolean NOT NULL DEFAULT false;
ALTER TABLE todo_messages ADD COLUMN by_assistant boolean NOT NULL DEFAULT false;
