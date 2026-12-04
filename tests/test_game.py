"""Règles pures, sans HTTP."""

import random

from app import game


def test_code():
    code = game.new_code(random.Random(1))
    assert len(code) == 6 and all(c in game.ALPHABET for c in code) and code.isupper()


def test_normalize():
    assert game.normalize("  Le Château ! ") == "chateau" == game.normalize("chateau")
    assert game.normalize("L'arc-en-ciel") == game.normalize("arc en ciel")
    assert game.normalize("Œuf au plat") == "oeuf au plat"
    assert game.normalize("la") == "la"


def test_accused():
    assert game.accused([3, 3, 4]) == 3
    assert game.accused([3, 4]) is None  # égalité : l'imposteur s'en sort
    assert game.accused([]) is None


def test_valid_points():
    assert game.valid_points([[0, 0], [119, 5]]) == [[0, 0], [119, 5]]
    for bad in (None, [], [[0, 120]], [[1.5, 2]], [[True, 1]], [[1, 2, 3]], [[0, 0]] * 2001):
        assert game.valid_points(bad) is None


def test_words():
    assert all(words for words in game.WORDS.values())
    theme, word = game.pick_word(random.Random(2))
    assert word in game.WORDS[theme]
