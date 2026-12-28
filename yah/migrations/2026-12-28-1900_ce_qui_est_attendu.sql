-- Une demande rangée en « plus tard » dit ce qu'elle attend. Celles d'avant n'ont pas de raison, sauf celles que la personne a rangées elle-même.
ALTER TABLE threads ADD COLUMN waiting_for text CHECK (waiting_for <> '');
UPDATE threads t SET waiting_for = 'la personne l''a rangée là'
WHERE t.status = 'ouverte' AND t.queue = 'later' AND EXISTS (
    SELECT 1 FROM thread_messages m WHERE m.thread_id = t.id AND m.kind = 'rangee' AND m.author_key = 'personne' AND m.detail ->> 'queue' = 'later');
