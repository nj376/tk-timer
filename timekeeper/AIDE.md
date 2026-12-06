# Aide de Time Keeper

Time Keeper mesure le temps passé sur chaque dossier client, rattaché à son repo Git : timer, jobs, compteurs, forfait mensuel et export Markdown et Excel. Tout est enregistré dans le repo client (`.timekeeper/`, `timesheets/`) ; l'outil ne fait jamais de commit ni de push.

Un **job** s'écrit de préférence `Projet : activité`. Dans une journée, on peut passer d'un job à l'autre et y revenir : les temps s'additionnent.

## Configurer un repo

Dans le repo client :

```sh
tk init                     # questions dans un terminal
tk init --nom ACME --depart 2026-09-01 --jours 7,5 --heures 7 --hooks   # sans question
```

Ou dans l'appli : **Fichier › Configurer un repo...** Les deux produisent le même résultat :

```
.timekeeper/config.json      paramètres (à versionner)
.timekeeper/timelog.jsonl    journal des événements (à versionner)
timesheets/                  exports mensuels (à versionner)
.claude/settings.json        hooks Claude Code (à versionner)
.gitignore                   + .timekeeper/heartbeat et .timekeeper/timelog.lock
```

- **Jours de forfait** : par quarts uniquement (7, 7,25, 7,5, 7,75…). `0` = pas de forfait : tout fonctionne, sans jauge ni alerte.
- **Heures par jour** : entier de 1 à 24.
- Le premier mois est au prorata des jours ouvrés restants depuis la date de départ.

Changer le forfait plus tard ajoute une période sans toucher aux mois passés :

```sh
tk config --jours 10                     # à partir du mois en cours
tk config --jours 10 --depuis 2027-01    # à partir d'un mois choisi
```

Ne jamais suivre un repo : `tk ignore` (crée `.timekeeper-ignore`, valable sur tous les Mac). Pour revenir : `tk unignore`.

## Usage quotidien (CLI)

```sh
tk start "Projet : activité"   # démarre (sans argument : reprend le dernier job)
tk pause                       # pause / reprise
tk new-job "Projet : autre"    # clôture le segment et repart sur un nouveau job
tk comment "Maquette validée"  # commentaire sur le job en cours
tk stop
tk status                      # état, compteurs, forfait
tk export [AAAA-MM]            # écrit timesheets/AAAA-MM.md et .xlsx (mois en cours)
```

Exemple de `tk status` :

```
Dossier       ACME
État          ● en cours depuis 10:48
Job           Site vitrine : création workflow
Segment       1h12
Aujourd'hui   5h42
Ce mois       40h24 / 52h30 (76 %)  alerte à 42h00
Depuis 01/09  121h22
Hooks         actifs, dernière activité 11:56
```

### Corriger

```sh
tk log [--day 2026-11-26]                                 # segments du jour, avec leur heure de début
tk edit 09:00 --start 08:30 --end 10:00 [--job "…"]       # corriger le segment de 09:00
tk edit 09:00 --delete                                    # le supprimer
tk edit --add --start 14:00 --end 15:15 --job "…"         # ajouter un segment oublié
tk stop --at 18:00                                        # régler un timer resté ouvert
```

`--day` vaut aujourd'hui par défaut. Un segment qui en chevauche un autre est signalé (« ⚠ Chevauche… ») mais enregistré. Le journal n'est jamais réécrit : une correction est un nouvel événement.

Codes de retour : 0 = succès, 1 = erreur, 2 = saisie manquante ou invalide. Hors terminal (Claude Code), aucune question n'est posée : tout passe par les options.

## Export mensuel

`tk export` (ou EXPORT dans l'appli) écrit deux fichiers. L'appli les écrit aussi d'elle-même quand on ferme sa fenêtre ou qu'on la quitte.

**`timesheets/AAAA-MM.md`**, le journal de travail : jour par jour, le temps par job, les commentaires, puis un récapitulatif du forfait. Sous chaque jour travaillé figurent aussi **les commits Git du jour** (les tiens, d'après `git config user.email`), sans les merges ni les commits qui ne touchent que `.timekeeper/` et `timesheets/`, et les résumés de session Claude Code. Les tokens Claude Code y figurent aussi : par jour et par projet, et dans le récapitulatif, le total du mois par projet avec le cumul depuis le début.

**`timesheets/AAAA-MM.xlsx`**, la feuille de temps à archiver ou à remettre au client, sans les commits ni les résumés de session :

- onglet **Récapitulatif** (en premier, A4 portrait) : informations du dossier, synthèse du mois (heures prévues au forfait, effectuées, jours travaillés, écart et consommation du forfait), répartition par projet et par job avec la part de chacun ;
- onglet **Détail** (A4 paysage) : une bande par jour travaillé avec son total, puis une ligne par job (projet, activité, durée, commentaires), total du mois en bas.

Sans forfait, les lignes « prévues », « écart » et « consommation » n'apparaissent pas. Un job sans « : » est classé « Général ». Toutes les sommes sont des formules : corriger une durée à la main met à jour les totaux. Les durées sont de vraies durées Excel (affichées `5h42`), avec leur équivalent en heures décimales et en jours. Le fichier est régénéré à chaque export : une mise en page faite à la main serait écrasée, travaille sur une copie.

## Hooks Claude Code

```sh
tk install-hooks       # ajoute les hooks dans .claude/settings.json, sans toucher aux autres
tk uninstall-hooks     # retire uniquement ceux du time keeper
```

Ce qu'ils font :

- **Ouverture de session** : notification si le timer est arrêté ou resté ouvert.
- **Chaque message et chaque action de Claude** : battement de cœur (activité). Une longue tâche menée par Claude compte comme du temps passé.
- **30 min sans activité** (réglable) : le timer est arrêté à l'heure de la dernière activité, avec une notification « Timer arrêté à 18h12 ». Cet arrêt automatique ne concerne que les segments où Claude a eu de l'activité : un timer lancé à la main pour du travail hors Claude Code n'est jamais arrêté.
- **Fin de session** : STOP si le timer tourne, et un commentaire automatique sous le job en cours qui résume la session : « Session Claude Code : 23 messages, 14 fichiers modifiés (export.py, cli.py, gui.py, +11) ». Seuls le nombre de messages et les fichiers modifiés du repo sont retenus, jamais le texte des messages.
- **Tokens** : en cours de session (au plus toutes les 5 minutes, pour ne pas gonfler le journal) et à la fin, les tokens consommés par Claude (sous-agents compris) sont relevés dans le journal de session de Claude Code et enregistrés par jour et par job. Une session très longue ou jamais fermée est donc comptée au fil de l'eau. Chaque réponse est rattachée au job qui tournait à ce moment-là. L'entrée compte tout ce que Claude a lu, cache compris ; la sortie, tout ce qu'il a écrit. Une session reprise n'est jamais comptée deux fois.
- **Forfait** : alerte à 80 % puis à 100 %, une seule fois par mois (y compris d'un Mac à l'autre).

Les hooks n'écrivent jamais rien dans la conversation (zéro token), sortent toujours en code 0 et ne font rien si `tk` n'est pas installé sur le Mac ou si le repo n'est pas configuré.

Le battement de cœur se désactive dans les paramètres (`tk config --battement off`).

### Autoriser les notifications

Les notifications passent par `osascript` : macOS les attribue à **Éditeur de script**. La première fois, macOS peut demander l'autorisation. Si aucune notification n'apparaît :

1. lance une fois dans un terminal `osascript -e 'display notification "test" with title "Time Keeper"'` ;
2. vérifie **Réglages Système › Notifications › Éditeur de script** : notifications autorisées.

## Application

```sh
tk gui                 # ouvre l'appli sur le repo courant (processus séparé, rend la main)
```

Ou `/Applications/Time Keeper.app`, qui rouvre le dernier repo utilisé.

- Une fenêtre par repo ; **Fichier › Ouvrir un repo...** (⌘O) en ouvre une autre. **Repos récents** dans le même menu.
- START / PAUSE / REPRENDRE, STOP, NEW JOB (autocomplétion sur les jobs déjà utilisés), commentaire (Entrée pour valider), EXPORT (.md et .xlsx).
- Icône ⌃ : mode minimal (barre fine). Icône ⬆ : mise à jour. Icône ⚙ : paramètres.
- Sous chaque compteur (aujourd'hui, ce mois, depuis le début) : les tokens Claude Code, entrée / sortie, dès qu'une session en a enregistré. Aussi dans `tk status`.
- Les changements faits par la CLI ou les hooks apparaissent dans la seconde.

## Langue

Français ou anglais, pour l'appli, la CLI, les notifications et l'export. **Langue** dans les paramètres (⚙), ou menu **Langue / Language** ; dans un terminal : `tk lang en` ou `tk lang fr`. Le choix vaut pour tout le Mac. Les noms de jobs et les commentaires ne sont jamais traduits.

Les options de la CLI existent aussi en anglais (`--name`, `--start-date`, `--days`, `--hours`, `--from`, `--idle`, `--heartbeat`).

## Mises à jour

Rien ne s'installe jamais tout seul : la mise à jour se fait à ta demande.

- Dans l'appli : icône **⬆** en haut de la fenêtre, ou menu **Aide › Mettre à jour...** Le bouton **Mettre à jour** vérifie s'il existe une nouvelle version ; s'il y en a une, il devient **Installer la mise à jour**, puis **Relancer Time Keeper**.
- Dans un terminal : `tk update` vérifie et installe seulement s'il y a plus récent. `tk version` vérifie sans rien installer.
- L'appli vérifie aussi au démarrage, puis une fois par jour, et affiche un bandeau si une version est disponible. Elle n'installe rien.

La vérification interroge GitHub (dépôt public, aucun compte nécessaire). Sans réseau, elle abandonne sans bloquer.

## À propos

Menu **Time Keeper › À propos de Time Keeper** : version installée, licence (MIT), lien vers le site de présentation et bouton **Mettre à jour**. En ligne de commande : `tk version`.
