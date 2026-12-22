# yah-server

Le service et le site de yah : lis `README.md`, puis `docs/modele.md` et `docs/lexique.md`.

- Le format des messages et des demandes (`yah/routes/threads.py`, `docs/api.md`) lie ce dépôt à yah-client : le changer se fait
  dans les deux.
- Une notion, un nom : ceux de `docs/lexique.md`, dans le code comme à l'écran.
- Une erreur se lève et se dit ; pas de repli qui la masque, pas de code gardé pour une ancienne version.
- Tests : `uv run pytest -q <fichiers touchés>` ; la CI lance tout.
