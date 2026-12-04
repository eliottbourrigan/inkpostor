"""Règles du jeu, sans HTTP ni base : codes, mots, votes, devinette."""

import random
import unicodedata
from collections import Counter

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # majuscules et chiffres, sans I/O/0/1 ambigus
CODE_LEN = 6
MIN_PLAYERS, MAX_PLAYERS = 3, 8  # 8 couleurs foncées
ROUNDS = 2  # chaque joueur trace ROUNDS traits par manche…
MAX_ROUNDS = 4  # …et jusqu'à MAX_ROUNDS si la majorité reporte le vote
SIZE = 120  # côté du canevas, en pixels « Paint »
MAX_POINTS = 2000
NAME_MAX = 14

WORDS = {
    "Animaux": [
        "chat",
        "girafe",
        "escargot",
        "pieuvre",
        "kangourou",
        "hibou",
        "requin",
        "papillon",
        "éléphant",
        "tortue",
        "crabe",
        "serpent",
        "flamant rose",
        "chauve-souris",
    ],
    "Cuisine": [
        "pizza",
        "croissant",
        "baguette",
        "fromage",
        "banane",
        "ananas",
        "spaghetti",
        "œuf au plat",
        "glace",
        "hamburger",
        "sushi",
        "crêpe",
        "pastèque",
        "fraise",
    ],
    "Objets": [
        "parapluie",
        "ciseaux",
        "lunettes",
        "ampoule",
        "clé",
        "bougie",
        "réveil",
        "téléphone",
        "chaussette",
        "brosse à dents",
        "cadenas",
        "aspirateur",
        "valise",
        "trombone",
    ],
    "Lieux": [
        "plage",
        "château",
        "volcan",
        "phare",
        "igloo",
        "pyramide",
        "tour Eiffel",
        "île déserte",
        "cimetière",
        "piscine",
        "moulin",
        "cabane",
        "désert",
        "grotte",
    ],
    "Transports": [
        "vélo",
        "fusée",
        "sous-marin",
        "montgolfière",
        "trottinette",
        "hélicoptère",
        "voilier",
        "tracteur",
        "train",
        "skateboard",
        "téléphérique",
        "ambulance",
    ],
    "Personnages": [
        "pirate",
        "sorcière",
        "astronaute",
        "fantôme",
        "robot",
        "vampire",
        "chevalier",
        "clown",
        "momie",
        "sirène",
        "ninja",
        "père Noël",
        "extraterrestre",
    ],
    "Nature": [
        "arc-en-ciel",
        "cactus",
        "champignon",
        "éclair",
        "tornade",
        "flocon",
        "palmier",
        "lune",
        "soleil",
        "montagne",
        "cascade",
        "étoile filante",
    ],
}


def new_code(rng=random) -> str:
    return "".join(rng.choice(ALPHABET) for _ in range(CODE_LEN))


def pick_word(rng=random) -> tuple[str, str]:
    theme = rng.choice(list(WORDS))
    return theme, rng.choice(WORDS[theme])


def clean_name(name: str) -> str:
    return " ".join(name.split())[:NAME_MAX]


def normalize(text: str) -> str:
    """« Le Château ! » → « chateau » : sans accents, casse, ponctuation ni article."""
    text = unicodedata.normalize("NFKD", text.lower().replace("œ", "oe"))
    text = "".join(c if c.isalnum() else " " for c in text if not unicodedata.combining(c))
    words = text.split()
    while len(words) > 1 and words[0] in {"le", "la", "les", "l", "un", "une", "des"}:
        words = words[1:]
    return " ".join(words)


def imposter_count(choice: int, n: int, rng=random) -> int:
    """Imposteurs de la manche : le choix de l'hôte (0 = au hasard), toujours entre 1 et n-1."""
    return rng.randint(1, n - 1) if choice == 0 else max(1, min(choice, n - 1))


def majority(n: int) -> int:
    """Nombre de demandes pour reporter le vote : plus de la moitié des joueurs."""
    return n // 2 + 1


def accused(votes: list[int]) -> int | None:
    """Joueur le plus désigné ; None en cas d'égalité ou sans vote (les imposteurs s'en sortent)."""
    top = Counter(votes).most_common(2)
    if not top or (len(top) == 2 and top[0][1] == top[1][1]):
        return None
    return top[0][0]


def valid_points(points) -> list[list[int]] | None:
    """Un trait : 1 à MAX_POINTS points entiers dans le canevas."""
    if not isinstance(points, list) or not 1 <= len(points) <= MAX_POINTS:
        return None
    out = []
    for p in points:
        if not (isinstance(p, list) and len(p) == 2 and all(type(v) is int and 0 <= v < SIZE for v in p)):
            return None
        out.append(p)
    return out
