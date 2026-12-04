"""Temps réel : un WebSocket par joueur pousse l'état de la partie (HTML du panneau + nouveaux traits).

La base fait foi : chaque connexion surveille `games.version`, ce qui marche aussi quand les joueurs
sont répartis sur les deux instances pendant un déploiement.
"""

import asyncio
import json
from contextlib import suppress
from urllib.parse import urlsplit

from fastapi import APIRouter, WebSocket

from app import db
from app.partie import find_game, find_player, panel, purge
from app.routes.play import COOKIE

router = APIRouter()


@router.websocket("/g/{code}/ws")
async def live(ws: WebSocket, code: str):
    origin = ws.headers.get("origin")
    if origin and urlsplit(origin).netloc != ws.headers.get("host"):
        await ws.close(4403)
        return
    await ws.accept()
    tasks = [
        asyncio.create_task(_pump(ws, code.upper(), ws.cookies.get(COOKIE, ""))),
        asyncio.create_task(_drain(ws)),
    ]
    finished, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    for t in pending:
        t.cancel()
    if any(t.exception() for t in finished):  # erreur serveur ou client parti en plein envoi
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
                rows = conn.execute(
                    "SELECT id, player_id, color, points FROM strokes WHERE game_id = ? AND id > ? ORDER BY id",
                    (g["id"], last_id),
                ).fetchall()
                version, sent = g["version"], sent + len(rows)
                last_id = rows[-1]["id"] if rows else last_id
                strokes = [{"id": r[0], "p": r[1], "c": r[2], "pts": json.loads(r[3])} for r in rows]
                msg = {"html": panel(conn, g, me), "reset": reset, "strokes": strokes}
        finally:
            conn.close()
        if msg is None:
            await ws.close(4404 if not g else 4403)
            return
        if msg:
            await ws.send_json(msg)
        await asyncio.sleep(0.15)
