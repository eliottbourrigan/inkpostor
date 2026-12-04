"""La partie en base : lecture, état vu par un joueur, règles qui font avancer la manche.

La base fait foi (deux instances tournent pendant un déploiement) : chaque écriture passe par
`with db.transaction(conn)` et relit la partie avec `locked()`.
"""

import random
import sqlite3

from fastapi import HTTPException

from app import config, game
from app.web import templates

GAME_PHASES = ("draw", "vote", "guess")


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
    return conn.execute(
        "INSERT INTO players(game_id, token, name, color, seat) VALUES (?, ?, ?, ?, ?)",
        (game_id, token, name, color, len(taken)),
    ).lastrowid


def locked(conn, game_id: int):
    """Relit la partie dans la transaction en cours (l'autre instance a pu la modifier)."""
    g = conn.execute("SELECT * FROM games WHERE id = ?", (game_id,)).fetchone()
    if not g:
        raise HTTPException(404, "Cette partie n'existe plus.")
    return g


def state(conn, g, me) -> dict:
    """Contexte des gabarits de la partie, vu par le joueur `me`."""
    players = players_of(conn, g["id"])
    n = len(players)
    votes = [p["vote_id"] for p in players if p["vote_id"]]
    return dict(
        g=g,
        me=me,
        players=players,
        by_id={p["id"]: p for p in players},
        n=n,
        drawer=players[g["turn"] % n] if g["phase"] == "draw" else None,
        total=g["rounds"] * n,
        is_host=me["id"] == g["host_id"],
        imposters=[p for p in players if p["imposter"]],
        choices=range(1, max(n, game.MIN_PLAYERS)),  # nombres d'imposteurs proposés à l'hôte
        tally={p["id"]: votes.count(p["id"]) for p in players},
        voted=len(votes),
        postponed=sum(p["postpone"] for p in players),
        majority=game.majority(n),
    )


def panel(conn, g, me) -> str:
    return templates.get_template("partials/_panel.html").render(**state(conn, g, me))


def start(conn, g, players) -> None:
    """Nouvelle manche : ordre de passage et imposteurs tirés au sort, nouveau mot."""
    order = random.sample(players, len(players))
    bad = set(p["id"] for p in random.sample(players, game.imposter_count(g["imposters"], len(players))))
    for seat, p in enumerate(order):
        conn.execute(
            "UPDATE players SET seat = ?, imposter = ?, vote_id = NULL, postpone = 0 WHERE id = ?",
            (seat, int(p["id"] in bad), p["id"]),
        )
    theme, word = game.pick_word()
    conn.execute("DELETE FROM strokes WHERE game_id = ?", (g["id"],))
    conn.execute(
        "UPDATE games SET phase = 'draw', round = round + 1, theme = ?, word = ?, turn = 0, rounds = ?, "
        "accused_id = NULL, guess = NULL, winner = NULL WHERE id = ?",
        (theme, word, game.ROUNDS, g["id"]),
    )


def advance(conn, g, n: int) -> None:
    """Trait suivant ; après le dernier, place au vote."""
    turn = g["turn"] + 1
    phase = "vote" if turn >= g["rounds"] * n else "draw"
    conn.execute("UPDATE games SET turn = ?, phase = ? WHERE id = ?", (turn, phase, g["id"]))


def resolve(conn, g, players) -> None:
    """Dépouillement : un imposteur désigné tente de deviner le mot ; sinon les imposteurs gagnent."""
    a = game.accused([p["vote_id"] for p in players if p["vote_id"]])
    if a is not None and any(p["id"] == a and p["imposter"] for p in players):
        conn.execute("UPDATE games SET phase = 'guess', accused_id = ? WHERE id = ?", (a, g["id"]))
    else:
        conn.execute("UPDATE games SET phase = 'end', accused_id = ?, winner = 'imposter' WHERE id = ?", (a, g["id"]))


def to_lobby(conn, game_id: int) -> None:
    conn.execute("DELETE FROM strokes WHERE game_id = ?", (game_id,))
    conn.execute("UPDATE players SET vote_id = NULL, postpone = 0 WHERE game_id = ?", (game_id,))
    conn.execute(
        "UPDATE games SET phase = 'lobby', turn = 0, accused_id = NULL, guess = NULL, winner = NULL WHERE id = ?",
        (game_id,),
    )


def remove(conn, g, me) -> None:
    """Un joueur s'en va : l'hôte passe la main, et une manche devenue impossible revient en salle d'attente."""
    conn.execute("DELETE FROM players WHERE id = ?", (me["id"],))
    conn.execute("UPDATE players SET vote_id = NULL WHERE vote_id = ?", (me["id"],))
    players = players_of(conn, g["id"])
    if not players:
        conn.execute("DELETE FROM games WHERE id = ?", (g["id"],))  # plus personne : partie terminée
        return
    if g["host_id"] == me["id"]:
        conn.execute("UPDATE games SET host_id = ? WHERE id = ?", (players[0]["id"], g["id"]))
    bad = sum(p["imposter"] for p in players)
    if g["phase"] in GAME_PHASES and (
        len(players) < game.MIN_PLAYERS or bad in (0, len(players)) or me["id"] == g["accused_id"]
    ):
        to_lobby(conn, g["id"])  # plus d'imposteur, plus personne qui connaît le mot, ou l'accusé parti
    elif g["phase"] == "vote" and all(p["vote_id"] for p in players):
        resolve(conn, g, players)
    touch(conn, g["id"])
