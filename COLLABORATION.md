# COLLABORATION

Journal de tout ce qui est fait sur le projet, en particulier les décisions techniques. Il sert à ne jamais se
poser deux fois la même question : le lire avant de commencer une session, ajouter une entrée à la fin.
La plus récente en haut. Une décision qui s'écarte d'un défaut de STACK.md (§5) est obligatoirement notée ici.

Format d'une entrée :

```
## AAAA-MM-JJ — sujet (qui)

- Fait : ce qui a changé, du point de vue de l'utilisateur puis des données (tables, routes, tâches).
- Décision : ce qui a été choisi — pourquoi — ce qui a été écarté.
- Question ouverte : ce qui reste à trancher, et par qui.
- À suivre : → TODO.md
```

<!-- entrées -->

## 2026-12-04 — Passage sur le boilerplate, plusieurs imposteurs (Eliott, avec Claude)

- Fait (joueurs) : l'hôte choisit en salle d'attente le nombre d'imposteurs (1 à N-1, ou « Au hasard »). Chaque
  imposteur sait combien ils sont (sauf au hasard), pas qui sont les autres. Un imposteur désigné par le vote
  tente seul de deviner le mot ; trouvé, son camp gagne. L'imposteur peut désormais tracer le premier trait.
- Fait (données) : colonnes ajoutées `games.imposters` (choix de l'hôte, 0 = au hasard) et `players.imposter`
  (1 = imposteur de la manche). `games.imposter_id` n'est plus lue ; la migration recopie sa valeur dans
  `players.imposter` pour qu'une manche en cours pendant le déploiement garde son imposteur. Route ajoutée :
  `POST /g/<code>/imposters` (hôte, salle d'attente). `/guess` est réservé à l'accusé (`games.accused_id`).
- Fait (stack) : Tailwind retiré au profit de `app/static/css/app.css` (couches CSS, mêmes tokens Windows 98) ;
  htmx et la police MS Sans Serif figés dans `vendor.toml` ; ruff ; `uv run check|shot|vendor|icons` ;
  `play.py` (410 lignes) découpé en `partie.py` (règles en base), `routes/play.py` et `routes/live.py` (WebSocket).
- Fait (mise en ligne) : `install.sh` et `remote-deploy.sh` supprimés ; le workflow appelle le workflow commun
  du boilerplate, donc `stack-deploy` sur le VPS. Mêmes utilisateur, dossiers (`/home/inkpostor/{app,data}`),
  services (`inkpostor@8060`, `@8061`) et domaine. Caddy écrit désormais `/var/log/caddy/inkpostor.access.log`,
  que le projet `monitoring` lit pour le trafic.
- Décision : Alpine n'est pas chargé — tout le comportement existait déjà en JS natif dans `app.js` (canevas,
  WebSocket, menus, boîtes), le réécrire en composants Alpine n'apportait rien — entrées `alpine-csp` et `inter`
  retirées de vendor.toml.
- Décision : nombre d'imposteurs choisi par l'hôte, avec « Au hasard » en option — un tirage toujours au hasard
  donnerait souvent des manches à 5-6 imposteurs sur 8, drôles une fois, lassantes ensuite.
- Décision : dépôt laissé sur `eliottbourrigan/inkpostor` (public, secrets du dépôt) plutôt que transféré dans
  l'organisation — le transfert ne se fait que depuis GitHub par Eliott → TODO.md. Conséquence : deploy.yml passe
  `VPS_HOST` et `VPS_SSH_KEY` explicitement, `secrets: inherit` ne traversant pas les propriétaires GitHub.
- Décision : job `ports` temporaire dans deploy.yml pour inscrire `inkpostor 8060` dans `/etc/stack/ports` avant
  le premier passage de stack-deploy (STACK.md §13 étape 4), faute d'accès SSH depuis la session ; sans lui,
  stack-deploy aurait pris d'autres ports et laissé tourner les anciennes instances. À retirer → TODO.md.
- À suivre : → TODO.md

