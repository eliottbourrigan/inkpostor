"""Toutes les routes du jeu : accueil, création, salle d'attente, manche, vote, WebSocket."""
import asyncio
import json
import random
import secrets
from contextlib import suppress
import sqlite3
from urllib.parse import urlsplit

from fastapi import APIRouter, Body, Depends, Form, HTTPException, Request, WebSocket
from fastapi.responses import RedirectResponse, Response

from app import config, db, game
from app.web import render, templates

router = APIRouter()
COOKIE, NAME_COOKIE = "ink", "ink_name"
TEN_YEARS = 10 * 365 * 86400



# --- accès aux données -------------------------------------------------------

def purge(conn: sqlite3.Connection) -> None:
    """Supprime les parties sans action depuis IDLE_MINUTES (joueurs et traits suivent en cascade)."""
    conn.execute("DELETE FROM games WHERE updated_at < datetime('now', ?)", (f"-{config.IDLE_MINUTES} minutes",))


def touch(conn, game_id: int) -> None:
    conn.execute("UPDATE games SET version = version + 1, updated_at = datetime('now') WHERE id = ?", (game_id,))


def find_game(conn, code: str):
    return conn.execute("SELECT * FROM games WHERE code = ?", (code.strip().upper(),)).fetchone()


def find_player(conn, game_id: int, token: str):
    return conn.execute("SELECT * FROM players WHERE game_id = ? AND token = ?", (game_id, token)).fetchone()


def players_of(conn, game_id: int) -> list:
    return conn.execute("SELECT * FROM players WHERE game_id = ? ORDER BY seat, id", (game_id,)).fetchall()


def add_player(conn, game_id: int, token: str, name: str) -> int:
    taken = {p["color"] for p in players_of(conn, game_id)}
    color = min(set(range(game.MAX_PLAYERS)) - taken)
    return conn.execute("INSERT INTO players(game_id, token, name, color, seat) VALUES (?, ?, ?, ?, ?)",
                        (game_id, token, name, color, len(taken))).lastrowid


def state(conn, g, me) -> dict:
    """Contexte des gabarits de la partie, vu par le joueur `me`."""
    players = players_of(conn, g["id"])
    by_id = {p["id"]: p for p in players}
    votes = [p["vote_id"] for p in players if p["vote_id"]]
    return dict(
        g=g, me=me, players=players, by_id=by_id, n=len(players),
        drawer=players[g["turn"] % len(players)] if g["phase"] == "draw" else None,
        total=g["rounds"] * len(players), is_host=me["id"] == g["host_id"],
        tally={pid: votes.count(pid) for pid in by_id}, voted=len(votes),
        postponed=sum(p["postpone"] for p in players), majority=game.majority(len(players)),
    )


def panel(conn, g, me) -> str:
    return templates.get_template("partials/_panel.html").render(**state(conn, g, me))


# --- règles appliquées en base -----------------------------------------------

def advance(conn, g, n: int) -> None:
    """Trait suivant ; après le dernier, place au vote."""
    turn = g["turn"] + 1
    phase = "vote" if turn >= g["rounds"] * n else "draw"
    conn.execute("UPDATE games SET turn = ?, phase = ? WHERE id = ?", (turn, phase, g["id"]))


def resolve(conn, g, players) -> None:
    """Dépouillement : imposteur désigné → il tente de deviner le mot ; sinon il gagne."""
    a = game.accused([p["vote_id"] for p in players if p["vote_id"]])
    if a is not None and a == g["imposter_id"]:
        conn.execute("UPDATE games SET phase = 'guess', accused_id = ? WHERE id = ?", (a, g["id"]))
    else:
        conn.execute("UPDATE games SET phase = 'end', accused_id = ?, winner = 'imposter' WHERE id = ?", (a, g["id"]))


def to_lobby(conn, game_id: int) -> None:
    conn.execute("DELETE FROM strokes WHERE game_id = ?", (game_id,))
    conn.execute("UPDATE players SET vote_id = NULL, postpone = 0 WHERE game_id = ?", (game_id,))
    conn.execute("UPDATE games SET phase = 'lobby', turn = 0, accused_id = NULL, guess = NULL, winner = NULL "
                 "WHERE id = ?", (game_id,))


# --- dépendance : joueur courant -----------------------------------------------

def current(code: str, request: Request, conn=Depends(db.get_db)):
    g = find_game(conn, code)
    if not g:
        raise HTTPException(404, "Cette partie n'existe pas ou a expiré.")
    me = find_player(conn, g["id"], request.cookies.get(COOKIE, ""))
    if not me:
        raise HTTPException(403, "Tu ne fais pas partie de cette partie.")
    return conn, g["id"], me


def locked(conn, game_id: int):
    """Relit la partie dans la transaction en cours (l'autre instance a pu la modifier)."""
    g = conn.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
    if not g:
        raise HTTPException(404, "Cette partie n'existe plus.")
    return g


def host_only(g, me) -> None:
    if g["host_id"] != me["id"]:
        raise HTTPException(403, "Seul l'hôte peut faire ça.")


# --- pages ---------------------------------------------------------------------

def home_page(request: Request, status_code: int = 200, **ctx):
    ctx.setdefault("name", request.cookies.get(NAME_COOKIE, ""))
    return render(request, "index.html", status_code=status_code, **{"code": "", "error": None, **ctx})


def enter(request: Request, code: str, token: str, name: str) -> RedirectResponse:
    resp = RedirectResponse(f"/g/{code}", status_code=303)
    secure = request.url.scheme == "https"
    resp.set_cookie(COOKIE, token, max_age=TEN_YEARS, httponly=True, samesite="lax", secure=secure)
    resp.set_cookie(NAME_COOKIE, name, max_age=TEN_YEARS, httponly=True, samesite="lax", secure=secure)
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
    return enter(request, code, token, name)


@router.post("/join")
def join(request: Request, code: str = Form(""), name: str = Form(""), conn=Depends(db.get_db)):
    name, code = game.clean_name(name), code.strip().upper()
    token = request.cookies.get(COOKIE) or secrets.token_urlsafe(16)
    purge(conn)
    with db.transaction(conn):
        g = find_game(conn, code) if code else None
        if g and find_player(conn, g["id"], token):
            return enter(request, g["code"], token, name)  # déjà dans la partie : on y retourne
        players = players_of(conn, g["id"]) if g else []
        error = ("Entre le code de la partie (6 caractères)." if not code
                 else "Aucune partie avec ce code." if not g
                 else "Choisis un pseudo." if not name
                 else "La partie a déjà commencé. Attends la prochaine manche." if g["phase"] != "lobby"
                 else f"La partie est complète ({game.MAX_PLAYERS} joueurs)." if len(players) >= game.MAX_PLAYERS
                 else "Ce pseudo est déjà pris dans cette partie." if name.lower() in {p["name"].lower() for p in players}
                 else None)
        if error:
            return home_page(request, 400, error=error, code=code, name=name)
        add_player(conn, g["id"], token, name)
        touch(conn, g["id"])
    return enter(request, g["code"], token, name)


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


# --- actions (HTMX, réponse vide : le WebSocket pousse le nouvel état) ----------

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
        imposter = random.choice(players)
        order = random.sample(players, len(players))
        if order[0]["id"] == imposter["id"]:  # l'imposteur ne commence jamais : il n'aurait aucun indice
            order = order[1:] + order[:1]
        for seat, p in enumerate(order):
            conn.execute("UPDATE players SET seat = ?, vote_id = NULL, postpone = 0 WHERE id = ?", (seat, p["id"]))
        theme, word = game.pick_word()
        conn.execute("DELETE FROM strokes WHERE game_id = ?", (gid,))
        conn.execute("UPDATE games SET phase = 'draw', round = round + 1, theme = ?, word = ?, imposter_id = ?, "
                     "turn = 0, rounds = ?, accused_id = NULL, guess = NULL, winner = NULL WHERE id = ?",
                     (theme, word, imposter["id"], game.ROUNDS, gid))
        touch(conn, gid)
    return Response(status_code=204)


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
        conn.execute("INSERT INTO strokes(game_id, player_id, color, points) VALUES (?, ?, ?, ?)",
                     (gid, me["id"], me["color"], json.dumps(points, separators=(",", ":"))))
        advance(conn, g, len(players))
        touch(conn, gid)
    return Response(status_code=204)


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
    return Response(status_code=204)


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
    return Response(status_code=204)


@router.post("/g/{code}/guess")
def guess(word: str = Form(""), ctx=Depends(current)):
    conn, gid, me = ctx
    with db.transaction(conn):
        g = locked(conn, gid)
        if g["phase"] != "guess" or g["imposter_id"] != me["id"]:
            raise HTTPException(409, "Ce n'est pas à toi de deviner.")
        word = " ".join(word.split())[:40]
        if not word:
            raise HTTPException(400, "Écris un mot.")
        won = game.normalize(word) == game.normalize(g["word"])
        conn.execute("UPDATE games SET phase = 'end', guess = ?, winner = ? WHERE id = ?",
                     (word, "imposter" if won else "players", gid))
        touch(conn, gid)
    return Response(status_code=204)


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
    return Response(status_code=204)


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
    return Response(status_code=204)


@router.post("/g/{code}/leave")
def leave(ctx=Depends(current)):
    conn, gid, me = ctx
    with db.transaction(conn):
        g = locked(conn, gid)
        conn.execute("DELETE FROM players WHERE id = ?", (me["id"],))
        conn.execute("UPDATE players SET vote_id = NULL WHERE vote_id = ?", (me["id"],))
        players = players_of(conn, gid)
        if not players:
            conn.execute("DELETE FROM games WHERE id = ?", (gid,))  # plus personne : partie terminée
        else:
            if g["host_id"] == me["id"]:
                conn.execute("UPDATE games SET host_id = ? WHERE id = ?", (players[0]["id"], gid))
            if g["phase"] in ("draw", "vote", "guess") and (
                    me["id"] == g["imposter_id"] or len(players) < game.MIN_PLAYERS):
                to_lobby(conn, gid)  # manche impossible à finir : retour en salle d'attente
            elif g["phase"] == "vote" and all(p["vote_id"] for p in players):
                resolve(conn, g, players)
            touch(conn, gid)
    return Response(status_code=204, headers={"HX-Redirect": "/"})


# --- temps réel ------------------------------------------------------------------

@router.websocket("/g/{code}/ws")
async def live(ws: WebSocket, code: str):
    """Pousse au joueur le nouvel état (HTML du panneau + nouveaux traits) dès que la partie change.

    La base fait foi : chaque connexion surveille `games.version`, ce qui marche aussi quand les joueurs
    sont répartis sur les deux instances pendant un déploiement."""
    origin = ws.headers.get("origin")
    if origin and urlsplit(origin).netloc != ws.headers.get("host"):
        await ws.close(4403)
        return
    await ws.accept()
    tasks = [asyncio.create_task(_pump(ws, code.upper(), ws.cookies.get(COOKIE, ""))),
             asyncio.create_task(_drain(ws))]
    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    for t in pending:
        t.cancel()
    if any(t.exception() for t in done):  # erreur serveur ou client parti en plein envoi
        with suppress(Exception):
            await ws.close(1011)  # le client se reconnecte


async def _drain(ws: WebSocket) -> None:
    async for _ in ws.iter_text():
        pass


async def _pump(ws: WebSocket, code: str, token: str) -> None:
    version, last_id, sent, ticks = None, 0, 0, 0
    while True:
        msg, ticks = False, ticks + 1
        conn = db.connect()
        try:
            if ticks % 200 == 1:
                purge(conn)
            g = find_game(conn, code)
            me = g and find_player(conn, g["id"], token)
            if not me:
                msg = None
            elif g["version"] != version:
                total = conn.execute("SELECT COUNT(*) FROM strokes WHERE game_id = ?", (g["id"],)).fetchone()[0]
                reset = version is None or total < sent
                if reset:
                    last_id = sent = 0
                rows = conn.execute("SELECT id, player_id, color, points FROM strokes WHERE game_id = ? AND id > ? "
                                    "ORDER BY id", (g["id"], last_id)).fetchall()
                version, sent = g["version"], sent + len(rows)
                last_id = rows[-1]["id"] if rows else last_id
                msg = {"html": panel(conn, g, me), "reset": reset,
                       "strokes": [{"id": r["id"], "p": r["player_id"], "c": r["color"],
                                    "pts": json.loads(r["points"])} for r in rows]}
        finally:
            conn.close()
        if msg is None:
            await ws.close(4404 if not g else 4403)
            return
        if msg:
            await ws.send_json(msg)
        await asyncio.sleep(0.15)
