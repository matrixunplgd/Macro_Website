from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import auth, market, brief_api, me, rotation_api, rates
from .config import get_settings

app = FastAPI(title="FX Macro Intelligence API", version="1.0.0",
              docs_url="/api/docs", openapi_url="/api/openapi.json")


@app.middleware("http")
async def guard(request: Request, call_next):
    """Reject cross-site writes (in addition to the SameSite cookie)."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin and origin != get_settings().frontend_url.rstrip("/"):
        return JSONResponse({"detail": "Cross-origin request refused"}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


for router in (auth.router, market.router, me.router, rotation_api.router, brief_api.router, rates.router):
    app.include_router(router, prefix="/api/v1")


@app.get("/api/health")
def health():
    return {"ok": True}
