from fastapi import Depends, FastAPI

from api.deps import require_api_key
from api.routes import router
from api.webhooks import router as webhook_router

app = FastAPI(title="RetailPilot API", version="1.0.0")
app.include_router(router, dependencies=[Depends(require_api_key)])
app.include_router(webhook_router)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}
