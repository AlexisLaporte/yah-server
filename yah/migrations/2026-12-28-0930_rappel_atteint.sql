-- Le dernier rappel atteint : une demande revenue à sa date presse, même si son échéance est loin (yah/agenda.py).
-- Pour les demandes d'avant, un rappel encore à venir l'emporte : on ne sait pas s'il a été posé après.
ALTER TABLE threads ADD COLUMN recalled_on date;
UPDATE threads t SET recalled_on = (SELECT max((m.detail ->> 'reminder')::date) FROM thread_messages m
                                    WHERE m.thread_id = t.id AND m.channel = 'rappel' AND m.detail ? 'reminder')
WHERE t.status = 'ouverte' AND t.reminders = '{}';
