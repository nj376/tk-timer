# Procédure de test

## 1. Tests automatiques

Ils couvrent le moteur de calcul, la CLI, l'export, les hooks (silence, code 0, arrêt auto, alertes), le contrôle des mises à jour et l'appli (hors écran).

**En local**, avant chaque commit :

```sh
.venv/bin/pytest -q
```

**Sur GitHub**, à chaque push (onglet *Actions* du dépôt, ou `gh run list`) :

| Job | Machine | Ce qu'il vérifie |
|---|---|---|
| `cli-et-hooks` | Linux, Python 3.11, **sans PySide6** | l'outil fonctionne sans l'appli (cas d'un Mac sans appli) et avec la plus ancienne version de Python acceptée |
| `macos-avec-appli` | macOS, Python récent, avec PySide6 | tout, y compris l'appli |

Un push dont les tests échouent ne doit pas être installé sur les Mac (`tk update`) avant correction.

## 2. Recette manuelle

À faire **avant de changer le numéro de version** (`pyproject.toml`), ou après une modification des hooks, des notifications ou de l'appli. Compter une quinzaine de minutes. Utiliser un repo de test, pas un repo client :

```sh
mkdir -p ~/tmp/tk-recette && cd ~/tmp/tk-recette && git init
```

### Installation

- [ ] `tk update` (ou Aide › Mettre à jour... : Installer, puis Relancer) puis `tk version` : bon commit, « à jour ». Un second `tk update` n'installe rien.
- [ ] `tk install-app` : `/Applications/Time Keeper.app` a l'icône « › tk », pas de copie dans `~/Applications`.

### CLI

- [ ] `tk init --nom Recette --jours 0,25 --heures 1 --hooks` : `.timekeeper/`, `timesheets/`, `.gitignore` et `.claude/settings.json` créés.
- [ ] `tk start "Recette : CLI"`, `tk pause` (×2), `tk comment "ok"`, `tk new-job "Recette : autre"`, `tk stop` : messages clairs.
- [ ] `tk status` et `tk log` : chiffres cohérents entre eux.
- [ ] `tk export` : `timesheets/AAAA-MM.md` lisible, dates en français. `timesheets/AAAA-MM.xlsx` s'ouvre dans Excel sans message de réparation ; onglets Récapitulatif puis Détail, comme `docs/excel/` ; le total se recalcule si on modifie une durée ; aperçu avant impression : Récapitulatif en A4 portrait, Détail en A4 paysage sur la largeur, en-tête du tableau répété ; aucun résumé de session ni commit.
- [ ] Une alerte de forfait apparaît (forfait minuscule) : notification macOS « Forfait Recette à 80 % » ou « à 100 % », une seule fois.

### Hooks dans une vraie session Claude Code

- [ ] Ouvrir Claude Code dans le repo, timer arrêté : notification « Time keeper arrêté · Recette ».
- [ ] `tk start "Recette : hooks"`, puis échanger avec Claude : `tk status` montre « Hooks actifs, dernière activité » qui avance.
- [ ] Rien dans la conversation ne vient du time keeper (aucun message, aucune erreur).
- [ ] `tk config --inactivite 1`, attendre 2 minutes, envoyer un message : notification « Timer arrêté à HHhMM », arrêt à l'heure de la dernière activité. Remettre `tk config --inactivite 30`.
- [ ] `tk start`, quitter Claude Code (`/exit`) : le timer est arrêté.

### Appli

- [ ] Double-clic sur l'app : rouvre le dernier repo (ou l'accueil au tout premier lancement).
- [ ] START / PAUSE / STOP / NEW JOB, commentaire, EXPORT (.md et .xlsx).
- [ ] Une commande `tk` dans un terminal apparaît dans l'appli en une seconde.
- [ ] Plier puis déplier : la fenêtre reprend sa taille. Quitter, relancer : état plié et position conservés.
- [ ] Paramètres : changer le forfait, enregistrer, `tk config` montre une nouvelle période.
- [ ] Aide (⌘?) et À propos (version, bouton Mettre à jour).
- [ ] Icône « › tk » dans le Dock pendant que l'app tourne.
- [ ] Bouton EN en haut de la fenêtre : tout passe en anglais (fenêtre, menus, aide), position et état plié conservés. `tk status` répond aussi en anglais. Bouton FR pour revenir.

### Langue

- [ ] `tk lang en`, puis `tk status`, `tk export` (dates « Thursday 26 November »), une notification de hook : tout en anglais. `tk lang fr` pour revenir.

### Plusieurs Mac (à chaque évolution du format des données)

- [ ] Timer lancé sur un Mac, commit + push, pull sur l'autre : `tk status` signale le timer resté ouvert « sur <autre Mac> », `tk stop --at HH:MM` le règle.

### Nettoyage

```sh
rm -rf ~/tmp/tk-recette
```
