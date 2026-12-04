"""Gabarits Jinja, assets versionnés."""

import hashlib
from functools import cache
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app import config, game
from app.icons import icon

APP = Path(__file__).resolve().parent
STATIC = APP / "static"
templates = Jinja2Templates(directory=APP / "templates")


@cache
def _version(path: str) -> str:
    return hashlib.md5((STATIC / path).read_bytes()).hexdigest()[:10]


def static(path: str) -> str:
    """URL d'un fichier statique avec empreinte : servi avec Cache-Control immutable (1 an)."""
    return f"/static/{path}?v={_version(path)}"


templates.env.globals.update(static=static, config=config, icon=icon, game=game)


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def render(request: Request, name: str, status_code: int = 200, **ctx):
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)
