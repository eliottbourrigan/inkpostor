# inkpostor

`https://inkpostor.ebgn.fr` · jeu de dessin à imposteurs façon Windows 98 / MS Paint.
FastAPI + HTMX + SQLite, sans build, mis en ligne par `git push` (stack `friponetgalopin/boilerplate`).

## Lancer en local

Il faut seulement [uv](https://docs.astral.sh/uv/), qui installe aussi Python :

```
uv sync       # dépendances dans .venv
uv run dev    # http://localhost:8000, rechargement auto
```

La base SQLite est dans `data/`, créé au premier lancement : le supprimer repart de zéro.

| Commande | Effet |
|---|---|
| `uv run check` | lint + tests, exactement ce que lance la CI ; un `git push` est refusé s'il échoue |
| `uv run shot` | captures 390×844 et 1280×800 dans `shots/` |
| `uv run vendor` | télécharge et vérifie htmx et la police, listés dans `vendor.toml` |
| `uv run icons` | icônes de la PWA depuis `app/static/icons/icon.svg` (`ICON_BG='#008080'`) |
| `git push` sur la branche par défaut | vérifie puis met en ligne (STACK.md §13) |

## Règles

1. Une partie = un code de 6 caractères (majuscules et chiffres). Lien direct : `/g/<CODE>`. 3 à 8 joueurs.
2. L'hôte choisit le nombre d'imposteurs (1 à N-1, ou « Au hasard » : personne ne sait combien).
   Tout le monde reçoit le même mot, sauf les imposteurs : « Vous êtes imposteur » (ils n'ont que le thème et
   ne savent pas qui sont les autres).
3. Ordre de passage tiré au sort. Chacun son tour, **un seul trait** sur le canevas commun (120 × 120 px,
   crayon 1 px), 2 tours. Chaque joueur a sa couleur foncée ; les **calques** isolent qui a dessiné quoi.
4. Vote : jauge en direct, on peut changer d'avis jusqu'au dernier vote. Si le plus désigné est un imposteur,
   il a une dernière chance de deviner le mot (trouvé : les imposteurs gagnent). Sinon, ou en cas d'égalité :
   écran bleu, les imposteurs gagnent. « Reporter le vote » : à la majorité, chacun retrace un trait (jusqu'à 4 tours).
5. Menus de Paint : Fichier (enregistrer le dessin, quitter), Édition (hôte : passer un absent, clore le vote,
   nouvelle manche), Affichage (mon mot, tous les joueurs), ? (règles).

## Fonctionnement

- Mots : `WORDS` dans `app/game.py`. Icônes pixel : `app/icons.py`.
- Données : tables `games`, `players`, `strokes` (`app/db.py`). Règles appliquées en base : `app/partie.py`.
- Temps réel : WebSocket `/g/<code>/ws` (`app/routes/live.py`) qui pousse le panneau HTML + les nouveaux traits
  dès que `games.version` change. La base fait foi, donc les deux instances restent cohérentes pendant un
  déploiement. Les actions passent par HTMX (`hx-post`, réponse 204), les traits par `POST /g/<code>/stroke` (JSON).
- Une partie est supprimée quand le dernier joueur la quitte, ou après 15 min sans action
  (`INKPOSTOR_IDLE_MINUTES`), vérifié à chaque requête (pas de tâche planifiée).
- Trafic : compté par le projet `monitoring` (admin.ebgn.fr) dans les journaux Caddy, sans script ni cookie.

## Prendre en main

[PITCH.md](PITCH.md) · [COLLABORATION.md](COLLABORATION.md) · [TODO.md](TODO.md) · [REVIEW.md](REVIEW.md) ·
[STACK.md](STACK.md) · [CLAUDE.md](CLAUDE.md)
