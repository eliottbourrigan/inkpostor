import json

import pytest
from starlette.websockets import WebSocketDisconnect

from app import db, game, partie


def create(c, name="Alice"):
    r = c.post("/create", data={"name": name}, follow_redirects=False)
    assert r.status_code == 303
    return r.headers["location"].rsplit("/", 1)[1]


def join(c, code, name):
    r = c.post("/join", data={"code": code.lower(), "name": name}, follow_redirects=False)
    assert r.status_code == 303, r.text
    return c


def row(sql, *args):
    conn = db.connect()
    try:
        return conn.execute(sql, args).fetchone()
    finally:
        conn.close()


@pytest.fixture
def table(client, make_client):
    """Partie de 3 joueurs lancée : (code, {id: client})."""
    code = create(client)
    bob, carol = join(make_client(), code, "Bob"), join(make_client(), code, "Carol")
    assert client.post(f"/g/{code}/start").status_code == 204
    g = row("SELECT id FROM games WHERE code = ?", code)
    by_name = {"Alice": client, "Bob": bob, "Carol": carol}
    conn = db.connect()
    clients = {p["id"]: by_name[p["name"]] for p in partie.players_of(conn, g["id"])}
    conn.close()
    return code, clients


def state(code):
    return row("SELECT * FROM games WHERE code = ?", code)


def seats(code):
    conn = db.connect()
    try:
        return [p["id"] for p in partie.players_of(conn, state(code)["id"])]
    finally:
        conn.close()


def bad(code):
    """Imposteurs de la manche en cours."""
    conn = db.connect()
    try:
        return [p["id"] for p in partie.players_of(conn, state(code)["id"]) if p["imposter"]]
    finally:
        conn.close()


def draw_all(code, clients):
    g = state(code)
    for i in range(g["turn"], g["rounds"] * len(clients)):
        pid = seats(code)[i % len(clients)]
        assert clients[pid].post(f"/g/{code}/stroke", json={"points": [[i, i], [i + 1, i]]}).status_code == 204


def test_home(client):
    r = client.get("/")
    assert r.status_code == 200 and "inkpostor" in r.text and 'action="/create"' in r.text
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert "/static/css/app.css?v=" in r.text and "/static/vendor/htmx.min.js?v=" in r.text


def test_create_refused_without_name(client):
    r = client.post("/create", data={"name": "  "})
    assert r.status_code == 400 and "Choisis un pseudo" in r.text


def test_create_and_lobby(client):
    code = create(client, "  Alice   B ")
    assert len(code) == 6
    r = client.get(f"/g/{code}")
    assert r.status_code == 200 and code in r.text and "Alice B" in r.text and "Salle d&#39;attente" in r.text
    assert "Lancer la manche" in r.text and "disabled" in r.text  # seul : impossible de lancer


def test_join_errors(client, make_client):
    code = create(client)
    other = make_client()
    assert "Aucune partie" in other.post("/join", data={"code": "ZZZZZZ", "name": "Bob"}).text
    assert "Choisis un pseudo" in other.post("/join", data={"code": code, "name": ""}).text
    assert "déjà pris" in other.post("/join", data={"code": code, "name": "alice"}).text
    for i in range(game.MAX_PLAYERS - 1):
        join(make_client(), code, f"J{i}")
    assert "complète" in other.post("/join", data={"code": code, "name": "Bob"}).text


def test_link_shows_join_form(client, make_client):
    code = create(client)
    r = make_client().get(f"/g/{code}")
    assert r.status_code == 200 and "Rejoindre la partie" in r.text and f'value="{code}"' in r.text
    assert make_client().get(f"/g/{code.lower()}", follow_redirects=False).status_code == 303
    assert "expiré" in client.get("/g/ZZZZZZ").text


def test_actions_refused_for_strangers(client, make_client):
    code = create(client)
    stranger = make_client()
    r = stranger.post(f"/g/{code}/start", headers={"HX-Request": "true"})
    assert r.status_code == 403 and "ne fais pas partie" in r.text
    assert client.post(f"/g/{code}/start", headers={"HX-Request": "true"}).status_code == 400  # < 3 joueurs


def test_only_host_starts(client, make_client):
    code = create(client)
    bob = join(make_client(), code, "Bob")
    join(make_client(), code, "Carol")
    assert bob.post(f"/g/{code}/start").status_code == 403


def test_round_word_and_imposter(table):
    code, clients = table
    g = state(code)
    assert g["phase"] == "draw" and g["word"] in game.WORDS[g["theme"]]
    assert len(bad(code)) == 1  # par défaut, un seul imposteur
    for pid, c in clients.items():
        html = c.get(f"/g/{code}").text
        if pid in bad(code):
            assert "Vous êtes imposteur" in html and g["word"] not in html
        else:
            assert g["word"] in html and "Vous êtes imposteur" not in html


def test_stroke_turns(table):
    code, clients = table
    first, second = seats(code)[:2]
    assert clients[second].post(f"/g/{code}/stroke", json={"points": [[1, 1]]}).status_code == 409
    assert clients[first].post(f"/g/{code}/stroke", json={"points": [[999, 1]]}).status_code == 400
    assert clients[first].post(f"/g/{code}/stroke", json={"points": [[1, 1], [5, 5]]}).status_code == 204
    assert clients[first].post(f"/g/{code}/stroke", json={"points": [[1, 1]]}).status_code == 409
    s = row("SELECT * FROM strokes")
    assert s["player_id"] == first and json.loads(s["points"]) == [[1, 1], [5, 5]]
    assert state(code)["turn"] == 1


def vote_all(code, clients, target_of):
    for pid, c in clients.items():
        assert c.post(f"/g/{code}/vote", data={"target": target_of(pid)}).status_code == 204


def test_imposter_caught_then_guesses_wrong(table):
    code, clients = table
    draw_all(code, clients)
    assert state(code)["phase"] == "vote"
    imp = bad(code)[0]
    other = next(p for p in clients if p != imp)
    assert clients[imp].post(f"/g/{code}/vote", data={"target": imp}).status_code == 400  # pas pour soi
    vote_all(code, clients, lambda pid: imp if pid != imp else other)
    assert state(code)["phase"] == "guess"
    assert clients[other].post(f"/g/{code}/guess", data={"word": "x"}).status_code == 409
    assert clients[imp].post(f"/g/{code}/guess", data={"word": "pas ça"}).status_code == 204
    g = state(code)
    assert g["phase"] == "end" and g["winner"] == "players"
    assert "Corbeille" in clients[other].get(f"/g/{code}").text


def test_imposter_guesses_word(table):
    code, clients = table
    draw_all(code, clients)
    imp = bad(code)[0]
    other = next(p for p in clients if p != imp)
    vote_all(code, clients, lambda pid: imp if pid != imp else other)
    clients[imp].post(f"/g/{code}/guess", data={"word": "  " + state(code)["word"].upper()})
    assert state(code)["winner"] == "imposter"
    assert "a deviné le mot" in clients[other].get(f"/g/{code}").text


def test_wrong_accusation(table):
    code, clients = table
    draw_all(code, clients)
    imp = bad(code)[0]
    a, b = [p for p in clients if p != imp]
    vote_all(code, clients, lambda pid: b if pid != b else a)
    g = state(code)
    assert g["phase"] == "end" and g["winner"] == "imposter" and g["accused_id"] == b
    assert 'id="bsod"' in clients[a].get(f"/g/{code}").text


def test_host_skip_and_again(table, client):
    code, clients = table
    for _ in range(game.ROUNDS * len(clients)):
        assert client.post(f"/g/{code}/skip").status_code == 204
    assert state(code)["phase"] == "vote"
    assert client.post(f"/g/{code}/skip").status_code == 400  # aucun vote
    pid = next(p for p, c in clients.items() if c is not client)
    target = next(p for p in clients if p != pid)
    clients[pid].post(f"/g/{code}/vote", data={"target": target})
    assert client.post(f"/g/{code}/skip").status_code == 204
    if state(code)["phase"] == "guess":
        client.post(f"/g/{code}/skip")
    assert state(code)["phase"] == "end"
    assert clients[pid].post(f"/g/{code}/again").status_code in (204, 403)
    assert client.post(f"/g/{code}/again").status_code == 204
    assert state(code)["phase"] == "lobby" and row("SELECT COUNT(*) FROM strokes")[0] == 0


def test_imposter_leaving_cancels_round(table):
    code, clients = table
    imp = bad(code)[0]
    r = clients[imp].post(f"/g/{code}/leave")
    assert r.status_code == 204 and r.headers["hx-redirect"] == "/"
    assert state(code)["phase"] == "lobby"


def test_last_player_leaving_deletes_game(client):
    code = create(client)
    client.post(f"/g/{code}/leave")
    assert state(code) is None


def test_idle_games_purged(client, make_client):
    code = create(client)
    conn = db.connect()
    conn.execute("UPDATE games SET updated_at = datetime('now', '-16 minutes')")
    conn.close()
    client.get("/")
    create(make_client(), "Bob")
    assert state(code) is None


def test_websocket_pushes_state(table):
    code, clients = table
    first = seats(code)[0]
    c = clients[first]
    with c.websocket_connect(f"/g/{code}/ws") as ws:
        m = ws.receive_json()
        assert m["reset"] and m["strokes"] == [] and "1/6</span>" in m["html"]
        c.post(f"/g/{code}/stroke", json={"points": [[2, 3]]})
        m = ws.receive_json()
        assert not m["reset"] and m["strokes"][0]["pts"] == [[2, 3]] and m["strokes"][0]["p"] == first
        assert "2/6</span>" in m["html"]


def test_websocket_refused(client, make_client):
    code = create(client)
    with make_client().websocket_connect(f"/g/{code}/ws") as ws, pytest.raises(WebSocketDisconnect) as closed:
        ws.receive_json()
    assert closed.value.code == 4403


def test_infra(client, tmp_path):
    from app import config

    assert client.get("/healthz").json() == {"ok": True}
    (tmp_path / f"drain-{config.PORT}").touch()
    assert client.get("/healthz/lb").status_code == 503
    assert "Disallow: /g/" in client.get("/robots.txt").text
    m = client.get("/manifest.webmanifest")
    assert m.status_code == 200 and m.json()["name"] == "inkpostor"
    assert client.get("/sw.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/static/fonts/ms-sans-serif.woff2?v=1").headers["cache-control"].endswith("immutable")
    assert client.get("/nope").status_code == 404


def test_postpone_vote(table):
    code, clients = table
    draw_all(code, clients)
    ids = list(clients)
    target = ids[1]
    clients[ids[0]].post(f"/g/{code}/vote", data={"target": target})
    assert clients[ids[0]].post(f"/g/{code}/postpone").status_code == 204
    assert clients[ids[0]].post(f"/g/{code}/postpone").status_code == 204  # change d'avis
    assert row("SELECT SUM(postpone) FROM players")[0] == 0
    clients[ids[0]].post(f"/g/{code}/postpone")
    assert "Reporter le vote (1/2)" in clients[ids[1]].get(f"/g/{code}").text
    clients[ids[1]].post(f"/g/{code}/postpone")  # 2 sur 3 : majorité
    g = state(code)
    assert g["phase"] == "draw" and g["rounds"] == game.ROUNDS + 1 and g["turn"] == game.ROUNDS * 3
    assert row("SELECT COUNT(*) FROM players WHERE vote_id IS NOT NULL OR postpone = 1")[0] == 0
    draw_all(code, clients)
    assert state(code)["phase"] == "vote"


def test_postpone_refused(table):
    code, clients = table
    first = next(iter(clients.values()))
    assert first.post(f"/g/{code}/postpone").status_code == 409  # pas pendant le dessin
    conn = db.connect()
    conn.execute("UPDATE games SET phase = 'vote', rounds = ?", (game.MAX_ROUNDS,))
    conn.close()
    assert first.post(f"/g/{code}/postpone").status_code == 409
