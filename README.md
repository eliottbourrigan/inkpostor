# inkpostor

Jeu de dessin à imposteur, façon Windows 98 / MS Paint. FastAPI + Jinja + HTMX + Tailwind v4, selon `stack.md`.

```
uv sync
uv run dev      # http://localhost:8000
uv run check    # css + tests
```

## Règles

1. Une partie = un code de 6 caractères (majuscules et chiffres). Lien direct : `/g/<CODE>`. 3 à 8 joueurs.
2. Tout le monde reçoit le même mot (et son thème), sauf l'imposteur : « Vous êtes imposteur » (il ne connaît que le thème).
3. Chacun son tour, **un seul trait** sur le canevas commun (120 × 120 px, crayon 1 px), 2 tours.
   Chaque joueur a sa couleur foncée ; à la fin, les **calques** isolent qui a dessiné quoi.
4. Vote : jauge de suspicion en direct, on peut changer d'avis jusqu'au dernier vote.
   Le plus désigné est l'imposteur → il a une dernière chance de deviner le mot. Sinon (ou égalité) : écran bleu, l'imposteur gagne.
5. L'hôte peut passer un joueur absent, clore le vote, relancer une manche.

## Fonctionnement

- Mots : `WORDS` dans `app/game.py`. Icônes pixel : `app/icons.py` (aussi source des PNG de la PWA).
- Temps réel : WebSocket `/g/<code>/ws` qui pousse le panneau HTML + les nouveaux traits dès que `games.version`
  change. La base SQLite fait foi, donc les deux instances du déploiement sans coupure restent cohérentes.
  Les actions passent par HTMX (`hx-post`), les traits par `POST /g/<code>/stroke` (JSON).
- Une partie est supprimée quand le dernier joueur la quitte, ou après 15 min sans action
  (`INKPOSTOR_IDLE_MINUTES`), vérifié à chaque requête (pas de tâche planifiée).
- Police : Pixelify Sans (OFL), `app/static/fonts/`.

## Mise en ligne

`git push` sur la branche par défaut → tests, puis déploiement sur le VPS (`.github/workflows/deploy.yml`) :
service `inkpostor@8060` / `inkpostor@8061` derrière Caddy, `https://inkpostor.ebgn.fr`.
Secrets du dépôt : `VPS_HOST`, `VPS_SSH_KEY`. DNS : `A inkpostor → IP du VPS`.
