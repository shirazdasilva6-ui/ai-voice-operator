import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings, production_problems
from .db import conn, pool
from .routes import billing, concierge, houses, ledger, metrics, oauth, vapi, whatsapp

logging.basicConfig(level=logging.INFO)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if problems := production_problems(settings):
        # Fail closed: refusing to start beats serving unauthenticated webhooks.
        raise RuntimeError("Unsafe production config: " + "; ".join(problems))
    pool.open(wait=True)
    yield
    pool.close()


docs = {} if not settings.is_production else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="AI Voice Operator", lifespan=lifespan, **docs)
app.add_middleware(CORSMiddleware, allow_origins=[get_settings().web_origin], allow_methods=["GET", "POST"], allow_headers=["*"])

PUBLIC_PATHS = ("/concierge/", "/widget.js")


@app.middleware("http")
async def public_cors(request: Request, call_next):
    """The concierge runs on every house's own website, so its few public paths answer any origin.
    No cookies or credentials are involved; each house's allowed sites are checked in the handler."""
    if not request.url.path.startswith(PUBLIC_PATHS):
        return await call_next(request)
    origin = request.headers.get("origin")
    resp = Response(status_code=204) if request.method == "OPTIONS" else await call_next(request)
    if origin:
        resp.headers.update({
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Max-Age": "600",
            "Vary": "Origin",
        })
    return resp


for r in (vapi.router, whatsapp.router, metrics.router, billing.router, concierge.router, ledger.router,
          houses.router, oauth.router):
    app.include_router(r)


@app.get("/health")
def health():
    """Liveness: the process is up. Says nothing about dependencies."""
    return {"ok": True}


@app.get("/ready")
def ready():
    """Readiness: the database answers. Point uptime monitors and load balancers here, not at /health."""
    try:
        with conn() as c:
            c.execute("select 1")
    except Exception:
        logging.getLogger(__name__).exception("readiness check: database unreachable")
        return JSONResponse({"ok": False, "database": "unreachable"}, status_code=503)
    return {"ok": True, "database": "ok"}
