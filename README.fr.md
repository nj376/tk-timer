# Time Keeper

*[English](README.md) · Français*

Time Keeper répond à trois questions, pour chaque dossier client : **combien de temps j'y passe, sur quoi exactement, et où j'en suis de mon forfait du mois.**

Il est pensé pour une façon de travailler précise : **un repo GitHub par dossier client**, et un travail mené presque toujours **à travers Claude Code**. Le suivi du temps est rattaché au repo : une fois le repo configuré, l'outil sait de quel client il s'agit, il n'y a plus rien à préciser.

<p align="center"><img src="docs/mode-emploi/en-cours.png" width="360" alt="Fenêtre principale de Time Keeper"></p>

**🌐 [Site web](https://nj376.github.io/tk-timer/fr/)** · **📖 [Mode d'emploi illustré](docs/MODE-EMPLOI.md)** : configurer un repo, suivre une journée, surveiller le forfait, exporter la feuille de temps.

## Ce que fait l'outil

**Mesurer le temps par job.** Un *job*, c'est ce sur quoi tu travailles, écrit `Projet : activité` (par exemple `Système de veille : création workflow`). Tu démarres, mets en pause, changes de job, arrêtes ; tu peux revenir sur un job plusieurs fois dans la journée, les temps s'additionnent. Des commentaires peuvent être ajoutés au job en cours (« maquette validée avec le client »).

**Compter sans y penser, grâce à Claude Code.** Les deux oublis classiques sont de ne pas démarrer le timer et de ne pas l'arrêter. Des *hooks* Claude Code s'en chargent :
- à l'ouverture d'une session, une notification macOS te rappelle que le timer est arrêté ;
- chaque message et chaque action de Claude comptent comme de l'activité, y compris une longue tâche que Claude mène seul ;
- après 30 minutes sans activité, le timer s'arrête de lui-même **à l'heure de la dernière activité** : aucun temps fantôme n'est compté ;
- les tokens consommés par Claude sont enregistrés au fil de l'eau (au plus toutes les 5 minutes), par jour et par projet ;
- à la fermeture de la session, le timer est arrêté proprement.

Ces hooks n'écrivent jamais rien dans la conversation : ils ne coûtent **aucun token**.

**Suivre le forfait mensuel.** Si le client a un forfait (par exemple 7,5 jours de 7 heures, soit 52h30 par mois), une jauge montre la consommation du mois, l'écart au forfait et lance une alerte à 80 % puis à 100 %. Le premier mois est calculé au prorata des jours ouvrés. Sans forfait, tout le reste fonctionne.

**Produire la feuille de temps.** Chaque mois, un classeur Excel à archiver ou à remettre au client (`timesheets/2026-11.xlsx` : un onglet Récapitulatif avec la synthèse du mois, le forfait et la répartition par projet et par job, et un onglet Détail jour par jour ; prêt à imprimer en A4), et un journal de travail Markdown (`timesheets/2026-11.md`), jour par jour et job par job, avec les commentaires, **les commits Git du jour** et un récapitulatif. Chaque session Claude Code laisse aussi un résumé automatique (nombre de messages, fichiers modifiés), sans jamais reprendre le texte des messages :

```markdown
### Jeudi 26 novembre 2026 | Total jour 5h00
- Site vitrine : création workflow = 2h00
  - Maquette validée avec le client
  - Session Claude Code : 18 messages, 6 fichiers modifiés (workflow.py, sources.yml, README.md, +3)
- Référentiel des procédures : analyse de l'existant = 3h00

*Commits :*
- `a1b2c3d` Workflow de veille : collecte des sources
- `e4f5a6b` Workflow de veille : filtrage par mots-clés

## Récapitulatif de novembre 2026
- Heures prévues au forfait : 52h30
- Heures effectuées : 60h00
- Écart au forfait : +7h30
```

**Trois façons de s'en servir**, qui partagent les mêmes données :
- **l'application macOS** : une petite fenêtre par repo, avec le timer, les compteurs (aujourd'hui, ce mois, depuis le début), la jauge du forfait et un mode minimal en barre fine ;
- **la commande `tk`** dans un terminal, ou directement depuis Claude Code (`tk start`, `tk status`, `tk export`…) ;
- **les hooks** Claude Code, qui travaillent en arrière-plan.

## Comment c'est fait

- **Les données vivent dans le repo client**, dans `.timekeeper/` : un journal d'événements en ajout seul (`timelog.jsonl`, une ligne n'est jamais modifiée, une correction est un nouvel événement) et les paramètres (`config.json`). Tous les chiffres sont recalculés à partir de ce journal.
- **Plusieurs Mac** : les données voyagent avec le repo par Git, rien d'autre à synchroniser. L'outil ne fait jamais de commit ni de push.
- **Plusieurs clients en même temps** : chaque repo est indépendant, avec sa propre fenêtre.
- **Bilingue** : français ou anglais (paramètres de l'appli, `tk lang en|fr`), pour l'appli, la CLI, les notifications et l'export.
- **Léger** : la commande `tk` et les hooks n'utilisent que la bibliothèque standard de Python ; seule l'application ajoute PySide6, en option.

## Installation (une fois par Mac)

Prérequis : macOS, Python 3.11 ou plus récent et [pipx](https://pipx.pypa.io).

```sh
brew install pipx && pipx ensurepath     # si pipx n'est pas encore installé (Mac Intel : voir plus bas)
```

Avec l'application graphique :

```sh
pipx install 'timekeeper[gui] @ git+https://github.com/nj376/tk-timer.git'
tk install-app        # crée /Applications/Time Keeper.app
```

Sans l'appli (par exemple un Mac sans écran) : CLI et hooks seuls, sans PySide6.

```sh
pipx install git+https://github.com/nj376/tk-timer.git
```

### Mise à jour

Sur chaque Mac :

```sh
tk update        # vérifie, et installe seulement s'il existe une version plus récente
```

Ou **Aide › Mettre à jour...** dans l'appli. Rien ne s'installe automatiquement ; l'appli affiche seulement un bandeau quand une nouvelle version existe.

Relancer `tk install-app` seulement si l'application ne démarre plus (changement de version de Python de pipx).

### Plusieurs Mac

Les données voyagent avec le repo client : `git pull` en arrivant, `git commit` + `git push` en partant. Rien d'autre à synchroniser. `heartbeat` et `timelog.lock` sont propres à chaque Mac (ignorés par Git).

Un timer resté ouvert sur un autre Mac est signalé (« timer resté ouvert sur MacBook ») : tu choisis l'heure de fin.

### Mac Intel

Homebrew ne prend plus en charge les Mac Intel (depuis septembre 2026) : son Python ne sait plus installer pipx. Utilise à la place le Python officiel de python.org :

1. `xcode-select --install` si Git n'est pas encore installé.
2. Installe **Python 3.13** depuis [python.org](https://www.python.org/downloads/macos/) (« macOS 64-bit universal2 installer »).
3. Installe pipx avec ce Python, en l'appelant par son chemin complet (`python` peut désigner un autre Python, Anaconda par exemple) :

   ```sh
   /usr/local/bin/python3.13 -m pip install --user pipx
   /usr/local/bin/python3.13 -m pipx ensurepath
   ```

4. Ferme et rouvre le Terminal, puis lance les commandes d'installation ci-dessus (`pipx install …`, `tk install-app`).

Les mises à jour fonctionnent ensuite comme sur les autres Mac (`tk update` ou l'icône ⬆).

## Utilisation

Pour démarrer, suis le **[mode d'emploi illustré](docs/MODE-EMPLOI.md)**, pas à pas avec des captures d'écran (en anglais : [`USER-GUIDE.md`](docs/USER-GUIDE.md)).

L'aide de référence (configuration d'un repo, CLI, corrections, hooks, notifications, appli) est dans [`timekeeper/AIDE.md`](timekeeper/AIDE.md) (en anglais : [`HELP.md`](timekeeper/HELP.md)). Il est aussi disponible :

- dans l'appli : menu **Aide › Aide de Time Keeper** (⌘?) ;
- dans un terminal : `tk aide`.

Version installée et vérification des mises à jour : `tk version`, ou **Time Keeper › À propos de Time Keeper** dans l'appli.

## Développement

```sh
python3 -m venv .venv
.venv/bin/pip install -e '.[gui,dev]'
.venv/bin/pytest -q
```

Les tests tournent aussi sur GitHub à chaque push (Linux sans l'appli, macOS avec). La procédure complète, avec la recette manuelle à faire avant chaque nouvelle version, est dans [`docs/RECETTE.md`](docs/RECETTE.md).

Modules :

| Fichier | Rôle |
|---|---|
| `timekeeper/engine.py` | moteur de calcul pur : segments, arrondis, compteurs, forfait |
| `timekeeper/store.py` | fichiers du repo client, verrou, validation de la configuration |
| `timekeeper/export.py` | export mensuel Markdown et Excel |
| `timekeeper/hooks.py` | hooks, battement de cœur, arrêt auto, alertes, installation des hooks |
| `timekeeper/xlsx.py` | écriture d'un classeur .xlsx minimal (bibliothèque standard) |
| `timekeeper/i18n.py` | traduction FR / EN, préférence de langue |
| `timekeeper/cli.py` | commande `tk` |
| `timekeeper/gui.py` | application PySide6 (extra `gui`) |
| `docs/mode-emploi/`, `docs/user-guide/` | captures des modes d'emploi [français](docs/MODE-EMPLOI.md) et [anglais](docs/USER-GUIDE.md) ; `docs/mode-emploi/build.py [en]` les régénère (données fictives, Excel pour la feuille de temps) |
| `docs/index.html`, `docs/fr/`, `docs/assets/` | [site web](https://nj376.github.io/tk-timer/fr/) (GitHub Pages, servi depuis `docs/`) |
| `docs/icon/` | icône (source SVG) ; `build.py` régénère `timekeeper/icon.icns` et `icon.png` |

## Licence

[MIT](LICENSE).
