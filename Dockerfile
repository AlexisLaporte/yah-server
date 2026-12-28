# yah, et ses commandes d'administration (« python -m yah »). Dépendances figées par empreinte.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.lock .
RUN pip install --no-cache-dir --disable-pip-version-check --require-hashes --only-binary=:all: -r requirements.lock
COPY yah yah
RUN useradd --system --no-create-home yah
USER yah
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 5010
# FORWARDED_ALLOW_IPS (compose.yaml) dit le seul relais dont yah croit X-Forwarded-For ; absent : 127.0.0.1.
# Un seul processus : les copies d'écran et de conversation, et les jetons reconnus, vivent en mémoire.
# Une page ouverte garde une connexion (/api/live) : l'arrêt n'attend pas qu'elle se ferme.
CMD ["python", "-m", "uvicorn", "--factory", "yah.app:create_app", "--host", "0.0.0.0", "--port", "5010", "--workers", "1", "--no-server-header", \
     "--timeout-graceful-shutdown", "5"]
