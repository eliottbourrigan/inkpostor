from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from starlette.exceptions import HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from app import config, db
from app.routes import play
from app.web import STATIC, render


@asynccontextmanager
async def lifespan(_):
    db.init()
    yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.include_router(play.router)

CSP = ("default-src 'self'; connect-src 'self' ws: wss:; img-src 'self' data:; object-src 'none'; "
       "base-uri 'none'; frame-ancestors 'none'")


@app.middleware("http")
async def headers(request: Request, call_next):
    response = await call_next(request)
    h = response.headers
    h["Content-Security-Policy"] = CSP
    h["X-Content-Type-Options"] = "nosniff"
    h["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if request.url.path.startswith("/static/") and "v=" in request.url.query:
        h["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    """HTMX → texte brut (affiché dans une boîte d'erreur) ; navigateur → page d'erreur Windows 98."""
    if request.headers.get("hx-request") or request.url.path.endswith("/stroke"):
        return PlainTextResponse(exc.detail, status_code=exc.status_code)
    message = "Cette page n'existe pas." if exc.detail == "Not Found" else exc.detail
    return render(request, "error.html", status_code=exc.status_code, message=message)


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/healthz/lb")
def healthz_lb():
    if Path(config.DATA_DIR, f"drain-{config.PORT}").exists():
        return PlainTextResponse("draining", status_code=503)
    return {"ok": True}


@app.get("/robots.txt", response_class=PlainTextResponse)
def robots():
    return "User-agent: *\nDisallow: /g/\n"


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    return FileResponse(STATIC / "js/sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/favicon.ico")
def favicon():
    return FileResponse(STATIC / "icons/icon-192.png", media_type="image/png",
                        headers={"Cache-Control": "public, max-age=86400"})
