"""Le schéma de l'API du site (/api/…), en JSON, sur la sortie : `pnpm types` en tire site/src/api/schema.ts.
Le service ne le sert pas."""
import json
import sys

from fastapi import FastAPI

from yah.routes import preferences, site, todos

app = FastAPI(title="yah")
app.include_router(site.router)
app.include_router(preferences.router)
app.include_router(todos.router)
schema = app.openapi()
schema["paths"] = {path: said for path, said in schema["paths"].items() if path.startswith("/api/")}
json.dump(schema, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
