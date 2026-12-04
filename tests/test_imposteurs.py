"""Plusieurs imposteurs : réglage de l'hôte, tirage, devinette, départs."""

import random

import pytest
from test_play import bad, create, draw_all, join, seats, state, vote_all

from app import db, game, partie


def test_imposter_count():
    assert game.imposter_count(1, 3) == 1
    assert game.imposter_count(5, 4) == 3  # jamais plus de n-1
    assert {game.imposter_count(0, 4, random.Random(s)) for s in range(50)} == {1, 2, 3}  # au hasard


@pytest.fixture
def four(client, make_client):
    """Salle d'attente de 4 joueurs : (code, hôte, {nom: client})."""
    code = create(client)
    others = {name: join(make_client(), code, name) for name in ("Bob", "Carol", "Dan")}
    return code, client, others


def clients_by_id(code, host, others):
    conn = db.connect()
    by_name = {"Alice": host, **others}
    ids = {p["id"]: by_name[p["name"]] for p in partie.players_of(conn, state(code)["id"])}
    conn.close()
    return ids


def test_host_sets_imposters(four):
    code, host, others = four
    assert others["Bob"].post(f"/g/{code}/imposters", data={"count": 2}).status_code == 403
    assert host.post(f"/g/{code}/imposters", data={"count": game.MAX_PLAYERS}).status_code == 400
    assert host.post(f"/g/{code}/imposters", data={"count": 2}).status_code == 204
    assert state(code)["imposters"] == 2
    assert "2 imposteurs à chaque manche" in others["Bob"].get(f"/g/{code}").text
    host.post(f"/g/{code}/start")
    assert len(bad(code)) == 2
    assert host.post(f"/g/{code}/imposters", data={"count": 1}).status_code == 409  # manche lancée
    pages = [c.get(f"/g/{code}").text for c in [host, *others.values()]]
    assert sum("Vous êtes 2 imposteurs" in html for html in pages) == 2
    assert sum("Les 2 imposteurs ne le connaissent pas" in html for html in pages) == 2


def test_random_imposters(four):
    code, host, others = four
    host.post(f"/g/{code}/imposters", data={"count": 0})
    assert "personne ne saura combien" in others["Bob"].get(f"/g/{code}").text
    host.post(f"/g/{code}/start")
    assert 1 <= len(bad(code)) <= 3
    assert "Mystère" in host.get(f"/g/{code}").text


def test_accused_imposter_guesses_alone(four):
    code, host, others = four
    host.post(f"/g/{code}/imposters", data={"count": 2})
    host.post(f"/g/{code}/start")
    clients = clients_by_id(code, host, others)
    caught, mate = bad(code)
    draw_all(code, clients)
    vote_all(code, clients, lambda pid: caught if pid != caught else mate)
    g = state(code)
    assert g["phase"] == "guess" and g["accused_id"] == caught
    assert clients[mate].post(f"/g/{code}/guess", data={"word": g["word"]}).status_code == 409
    clients[caught].post(f"/g/{code}/guess", data={"word": g["word"]})
    assert state(code)["winner"] == "imposter"
    assert "les imposteurs gagnent" in host.get(f"/g/{code}").text


def test_leaving_imposters(four):
    code, host, others = four
    host.post(f"/g/{code}/imposters", data={"count": 2})
    host.post(f"/g/{code}/start")
    clients = clients_by_id(code, host, others)
    first, second = bad(code)
    clients[first].post(f"/g/{code}/leave")
    assert state(code)["phase"] == "draw"  # il reste un imposteur : la manche continue
    clients[second].post(f"/g/{code}/leave")
    assert state(code)["phase"] == "lobby"  # plus aucun imposteur


def test_only_imposters_left_cancels_round(four):
    code, host, others = four
    host.post(f"/g/{code}/imposters", data={"count": 3})
    host.post(f"/g/{code}/start")
    clients = clients_by_id(code, host, others)
    good = next(p for p in clients if p not in bad(code))
    assert clients[good].post(f"/g/{code}/leave").status_code == 204
    assert state(code)["phase"] == "lobby"  # plus personne ne connaît le mot


def test_anyone_can_start_the_drawing(four):
    """L'imposteur peut tracer le premier trait : plus de règle qui l'en empêche."""
    code, host, others = four
    host.post(f"/g/{code}/imposters", data={"count": 3})
    for _ in range(20):
        host.post(f"/g/{code}/start")
        if seats(code)[0] in bad(code):
            return
        conn = db.connect()
        partie.to_lobby(conn, state(code)["id"])
        conn.close()
    pytest.fail("l'imposteur ne commence jamais")
