"""Les pages et actions du jeu : accueil, création, salle d'attente, manche, vote.

Les actions répondent 204 (hx-swap="none") : c'est le WebSocket (routes/live.py) qui pousse le nouvel état.
"""

import json
import secrets

from fastapi import APIRouter, Body, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse, Response

from app import config, db, game
from app.partie import (
    add_player,
    advance,
    find_game,
    find_player,
    locked,
    players_of,
    purge,
    remove,
    resolve,
    state,
    to_lobby,
    touch,
)
from app.partie import start as start_round
from app.web import render

router = APIRouter()
COOKIE, NAME_COOKIE = "ink", "ink_name"
TEN_YEARS = 10 * 365 * 86400


def done() -> Response:
    return Response(status_code=204)  # une instance par réponse : Starlette y ajoute ses en-têtes


# --- dépendance : joueur courant ---------------------------------------------


def current(code: str, request: Request, conn=Depends(db.get_db)):
    g = find_game(conn, code)
    if not g:
        raise HTTPException(404, "Cette partie n'existe pas ou a expiré.")
    me = find_player(conn, g["id"], request.cookies.get(COOKIE, ""))
    if not me:
        raise HTTPException(403, "Tu ne fais pas partie de cette partie.")
    return conn, g["id"], me


def host_only(g, me) -> None:
    if g["host_id"] != me["id"]:
        raise HTTPException(403, "Seul l'hôte peut faire ça.")


# --- pages -------------------------------------------------------------------


def home_page(request: Request, status_code: int = 200, **ctx):
    ctx.setdefault("pseudo", request.cookies.get(NAME_COOKIE, ""))
    return render(request, "index.html", status_code=status_code, **{"code": "", "error": None, **ctx})


def enter(code: str, token: str, name: str) -> RedirectResponse:
    resp = RedirectResponse(f"/g/{code}", status_code=303)
    for key, value in ((COOKIE, token), (NAME_COOKIE, name)):
        resp.set_cookie(key, value, max_age=TEN_YEARS, httponly=True, samesite="lax", secure=config.SECURE)
    return resp


@router.get("/")
def home(request: Request):
    return home_page(request)


@router.post("/create")
def create(request: Request, name: str = Form(""), conn=Depends(db.get_db)):
    name = game.clean_name(name)
    if not name:
        return home_page(request, 400, error="Choisis un pseudo pour créer une partie.")
    token = request.cookies.get(COOKIE) or secrets.token_urlsafe(16)
    purge(conn)
    with db.transaction(conn):
        code = game.new_code()
        while find_game(conn, code):
            code = game.new_code()
        gid = conn.execute("INSERT INTO games(code) VALUES (?)", (code,)).lastrowid
        conn.execute("UPDATE games SET host_id = ? WHERE id = ?", (add_player(conn, gid, token, name), gid))
    return enter(code, token, name)


def join_error(code: str, g, players: list, name: str) -> str | None:
    taken = {p["name"].lower() for p in players}
    if not code:
        return "Entre le code de la partie (6 caractères)."
    if not g:
        return "Aucune partie avec ce code."
    if not name:
        return "Choisis un pseudo."
    if g["phase"] != "lobby":
        return "La partie a déjà commencé. Attends la prochaine manche."
    if len(players) >= game.MAX_PLAYERS:
        return f"La partie est complète ({game.MAX_PLAYERS} joueurs)."
    if name.lower() in taken:
        return "Ce pseudo est déjà pris dans cette partie."
    return None


@router.post("/join")
def join(request: Request, code: str = Form(""), name: str = Form(""), conn=Depends(db.get_db)):
    name, code = game.clean_name(name), code.strip().upper()
    token = request.cookies.get(COOKIE) or secrets.token_urlsafe(16)
    purge(conn)
    with db.transaction(conn):
        g = find_game(conn, code) if code else None
        if g and find_player(conn, g["id"], token):
            return enter(g["code"], token, name)  # déjà dans la partie : on y retourne
        if error := join_error(code, g, players_of(conn, g["id"]) if g else [], name):
            return home_page(request, 400, error=error, code=code, pseudo=name)
        add_player(conn, g["id"], token, name)
        touch(conn, g["id"])
    return enter(g["code"], token, name)


@router.get("/g/{code}")
def page(request: Request, code: str, conn=Depends(db.get_db)):
    purge(conn)
    g = find_game(conn, code)
    if not g:
        raise HTTPException(404, "Cette partie n'existe pas ou a expiré.")
    if g["code"] != code:
        return RedirectResponse(f"/g/{g['code']}", status_code=303)
    me = find_player(conn, g["id"], request.cookies.get(COOKIE, ""))
    if not me:
        return home_page(request, code=g["code"])
    return render(request, "game.html", **state(conn, g, me))


# --- actions -----------------------------------------------------------------


@router.post("/g/{code}/imposters")
def imposters(count: int = Form(...), ctx=Depends(current)):
    """Hôte, en salle d'attente : nombre d'imposteurs de la prochaine manche (0 = au hasard)."""
    conn, gid, me = ctx
    if not 0 <= count < game.MAX_PLAYERS:
        raise HTTPException(400, "Nombre d'imposteurs impossible.")
    with db.transaction(conn):
        g = locked(conn, gid)
        host_only(g, me)
        if g["phase"] != "lobby":
            raise HTTPException(409, "La manche a déjà commencé.")
        conn.execute("UPDATE games SET imposters = ? WHERE id = ?", (count, gid))
        touch(conn, gid)
    return done()


@router.post("/g/{code}/start")
def start(ctx=Depends(current)):
    conn, gid, me = ctx
    with db.transaction(conn):
        g = locked(conn, gid)
        host_only(g, me)
        players = players_of(conn, gid)
        if g["phase"] != "lobby":
            raise HTTPException(409, "La manche a déjà commencé.")
        if len(players) < game.MIN_PLAYERS:
            raise HTTPException(400, f"Il faut au moins {game.MIN_PLAYERS} joueurs.")
        start_round(conn, g, players)
        touch(conn, gid)
    return done()


@router.post("/g/{code}/stroke")
def stroke(payload: dict = Body(...), ctx=Depends(current)):
    conn, gid, me = ctx
    points = game.valid_points(payload.get("points"))
    if points is None:
        raise HTTPException(400, "Trait invalide.")
    with db.transaction(conn):
        g = locked(conn, gid)
        players = players_of(conn, gid)
        if g["phase"] != "draw" or players[g["turn"] % len(players)]["id"] != me["id"]:
            raise HTTPException(409, "Ce n'est pas ton tour.")
        conn.execute(
            "INSERT INTO strokes(game_id, player_id, color, points) VALUES (?, ?, ?, ?)",
            (gid, me["id"], me["color"], json.dumps(points, separators=(",", ":"))),
        )
        advance(conn, g, len(players))
        touch(conn, gid)
    return done()


@router.post("/g/{code}/vote")
def vote(target: int = Form(...), ctx=Depends(current)):
    conn, gid, me = ctx
    with db.transaction(conn):
        g = locked(conn, gid)
        if g["phase"] != "vote":
            raise HTTPException(409, "Le vote est clos.")
        ids = {p["id"] for p in players_of(conn, gid)}
        if target == me["id"] or target not in ids:
            raise HTTPException(400, "Vote impossible.")
        conn.execute("UPDATE players SET vote_id = ? WHERE id = ?", (target, me["id"]))
        players = players_of(conn, gid)
        if all(p["vote_id"] for p in players):
            resolve(conn, g, players)
        touch(conn, gid)
    return done()


@router.post("/g/{code}/postpone")
def postpone(ctx=Depends(current)):
    """Demande (ou retire) le report du vote ; à la majorité, chacun retrace un trait puis on revote."""
    conn, gid, me = ctx
    with db.transaction(conn):
        g = locked(conn, gid)
        if g["phase"] != "vote":
            raise HTTPException(409, "Le vote est clos.")
        if g["rounds"] >= game.MAX_ROUNDS:
            raise HTTPException(409, "Plus de report possible : il faut voter !")
        conn.execute("UPDATE players SET postpone = 1 - postpone WHERE id = ?", (me["id"],))
        players = players_of(conn, gid)
        if sum(p["postpone"] for p in players) >= game.majority(len(players)):
            conn.execute("UPDATE players SET vote_id = NULL, postpone = 0 WHERE game_id = ?", (gid,))
            conn.execute("UPDATE games SET phase = 'draw', rounds = rounds + 1 WHERE id = ?", (gid,))
        touch(conn, gid)
    return done()


@router.post("/g/{code}/guess")
def guess(word: str = Form(""), ctx=Depends(current)):
    """L'imposteur démasqué tente le mot : trouvé, son camp gagne."""
    conn, gid, me = ctx
    with db.transaction(conn):
        g = locked(conn, gid)
        if g["phase"] != "guess" or g["accused_id"] != me["id"]:
            raise HTTPException(409, "Ce n'est pas à toi de deviner.")
        word = " ".join(word.split())[:40]
        if not word:
            raise HTTPException(400, "Écris un mot.")
        won = game.normalize(word) == game.normalize(g["word"])
        conn.execute(
            "UPDATE games SET phase = 'end', guess = ?, winner = ? WHERE id = ?",
            (word, "imposter" if won else "players", gid),
        )
        touch(conn, gid)
    return done()


@router.post("/g/{code}/skip")
def skip(ctx=Depends(current)):
    """Hôte : passe un joueur absent (son trait, le vote, la devinette)."""
    conn, gid, me = ctx
    with db.transaction(conn):
        g = locked(conn, gid)
        host_only(g, me)
        players = players_of(conn, gid)
        if g["phase"] == "draw":
            advance(conn, g, len(players))
        elif g["phase"] == "vote":
            if not any(p["vote_id"] for p in players):
                raise HTTPException(400, "Personne n'a encore voté.")
            resolve(conn, g, players)
        elif g["phase"] == "guess":
            conn.execute("UPDATE games SET phase = 'end', winner = 'players' WHERE id = ?", (gid,))
        else:
            raise HTTPException(409, "Rien à passer.")
        touch(conn, gid)
    return done()


@router.post("/g/{code}/again")
def again(ctx=Depends(current)):
    conn, gid, me = ctx
    with db.transaction(conn):
        g = locked(conn, gid)
        host_only(g, me)
        if g["phase"] != "end":
            raise HTTPException(409, "La manche n'est pas terminée.")
        to_lobby(conn, gid)
        touch(conn, gid)
    return done()


@router.post("/g/{code}/leave")
def leave(ctx=Depends(current)):
    conn, gid, me = ctx
    with db.transaction(conn):
        remove(conn, locked(conn, gid), me)
    return Response(status_code=204, headers={"HX-Redirect": "/"})
