# Mode d'emploi de Time Keeper

*[English](USER-GUIDE.md) · Français*

*Guide pas à pas, avec des captures d'écran. Pour le détail de chaque commande et de chaque option, voir l'aide de référence : [`AIDE.md`](../timekeeper/AIDE.md).*

Time Keeper mesure le temps que tu passes sur chaque dossier client, rattaché au repo Git de ce client. Ce guide te montre comment configurer un repo, suivre une journée de travail, surveiller ton forfait et produire la feuille de temps du mois.

Les captures montrent un client fictif, **ACME**, le jeudi 26 novembre 2026.

## Sommaire

1. [Trois mots à connaître](#1-trois-mots-à-connaître)
2. [Premier lancement](#2-premier-lancement)
3. [Configurer un repo client](#3-configurer-un-repo-client)
4. [La fenêtre principale](#4-la-fenêtre-principale)
5. [Une journée de travail](#5-une-journée-de-travail)
6. [Avec Claude Code : le suivi automatique](#6-avec-claude-code--le-suivi-automatique)
7. [Surveiller le forfait](#7-surveiller-le-forfait)
8. [Le mode minimal](#8-le-mode-minimal)
9. [Exporter la feuille de temps](#9-exporter-la-feuille-de-temps)
10. [Corriger une erreur](#10-corriger-une-erreur)
11. [Les paramètres](#11-les-paramètres)
12. [Travailler sur plusieurs Mac](#12-travailler-sur-plusieurs-mac)
13. [Mises à jour](#13-mises-à-jour)
14. [Questions fréquentes](#14-questions-fréquentes)

L'installation est décrite dans le [README](../README.fr.md#installation-une-fois-par-mac).

---

## 1. Trois mots à connaître

- **Repo client** : un dossier Git par client. Time Keeper y range ses données (`.timekeeper/`) et ses feuilles de temps (`timesheets/`). Une fois le repo configuré, l'outil sait de quel client il s'agit.
- **Job** : ce sur quoi tu travailles, écrit `Projet : activité`, par exemple `Site vitrine : création workflow`. Un job sans « : » est rangé dans le projet « Général ». Dans une journée, tu peux passer d'un job à l'autre et y revenir : les temps s'additionnent.
- **Forfait** : le nombre de jours prévus par mois avec le client (par exemple 7,5 jours de 7 heures, soit 52h30). Il est facultatif : sans forfait, tout le reste fonctionne.

## 2. Premier lancement

Ouvre **Time Keeper** depuis le dossier Applications (ou tape `tk gui` dans le terminal d'un repo). La première fois, l'appli te demande quel repo suivre :

<p align="center"><img src="mode-emploi/bienvenue.png" width="460" alt="Fenêtre de bienvenue"></p>

- **Ouvrir un repo...** : pour un repo déjà configuré (sur un autre Mac, par exemple).
- **Configurer un repo...** : pour un nouveau client.

Ensuite, l'appli rouvre toujours le dernier repo utilisé. Les autres sont dans **Fichier › Repos récents**.

## 3. Configurer un repo client

Si tu ouvres un repo qui n'est pas encore suivi, l'appli te propose de le configurer :

<p align="center"><img src="mode-emploi/repo-non-suivi.png" width="408" alt="Repo pas encore suivi"></p>

**Ne jamais suivre ce repo** sert pour un repo qui n'est pas un dossier client : la question ne sera plus posée, sur aucun Mac.

**Configurer** (ou **Fichier › Configurer un repo...**, ⌘N) ouvre le formulaire :

<p align="center"><img src="mode-emploi/configurer.png" width="520" alt="Formulaire de configuration d'un repo"></p>

| Champ | Ce qu'il faut mettre |
|---|---|
| **Repo** | le dossier du client (bouton **Choisir...**) |
| **Nom du dossier** | le nom du client, tel qu'il apparaîtra sur la feuille de temps |
| **Date de départ** | le début de la mission ; le premier mois est compté au prorata des jours ouvrés |
| **Jours de forfait par mois** | par quarts de jour (7, 7,25, 7,5…) ; `0` = pas de forfait |
| **Heures par jour** | la durée d'une journée, pour convertir les heures en jours |
| **Arrêt auto après inactivité** | au bout de combien de minutes sans activité Claude Code le timer s'arrête seul (30 par défaut) |
| **Installer les hooks Claude Code** | à laisser coché si tu travailles avec Claude Code (voir [section 6](#6-avec-claude-code--le-suivi-automatique)) |

L'encadré vert calcule le forfait mensuel et le seuil d'alerte (80 %). Le cadre gris liste ce qui sera créé dans le repo.

> Dans un terminal, `tk init` pose les mêmes questions, et donne le même résultat.

## 4. La fenêtre principale

<p align="center"><img src="mode-emploi/en-cours.png" width="400" alt="Fenêtre principale, timer en cours"></p>

De haut en bas :

1. **L'état du timer** : « En cours » (vert), « En pause » (orange) ou « Arrêté » (gris). À droite, trois icônes : **⌃** passe en [mode minimal](#8-le-mode-minimal), **⬆** vérifie les [mises à jour](#13-mises-à-jour), **⚙** ouvre les [paramètres](#11-les-paramètres).
2. **Le nom du client**, le chemin du repo et la date du jour.
3. **Le job en cours** et le chronomètre du segment en cours (depuis le dernier démarrage, reprise ou changement de job).
4. **Les boutons** START / PAUSE / REPRENDRE, STOP et NEW JOB.
5. **Trois compteurs** : aujourd'hui, ce mois, depuis la date de départ. Sous chaque compteur, les tokens consommés par Claude Code (entrée / sortie), dès qu'une session en a enregistré.
6. **Le forfait du mois** : heures faites sur heures prévues, pourcentage, jauge avec un repère à 80 %, et l'écart (négatif tant que le forfait n'est pas atteint).
7. **Le champ « Libellé du job en cours »** pour ajouter un commentaire au job (voir plus bas).
8. **En bas** : l'état des hooks Claude Code et l'heure de la dernière activité, et le bouton **EXPORT**.

La fenêtre se met à jour toute seule : ce que font la commande `tk` ou les hooks apparaît dans la seconde.

## 5. Une journée de travail

### Démarrer

Le matin, le timer est arrêté. Le dernier job utilisé est affiché :

<p align="center"><img src="mode-emploi/arrete.png" width="400" alt="Timer arrêté"></p>

- **START** démarre le décompte sur ce job.
- **NEW JOB** permet d'en choisir un autre avant de démarrer.

### Choisir ou créer un job

**NEW JOB** ouvre cette fenêtre :

<p align="center"><img src="mode-emploi/nouveau-job.png" width="440" alt="Choix d'un job"></p>

Tape `Projet : activité`, ou clique sur un job déjà utilisé (double-clic pour valider directement). La saisie propose les jobs existants dès les premières lettres : utiliser toujours le même libellé garde les totaux propres.

Si le timer tourne, **NEW JOB** clôture le segment en cours et repart aussitôt sur le nouveau job : pas besoin de faire STOP puis START.

### Faire une pause

**PAUSE** suspend le décompte, **REPRENDRE** le relance sur le même job :

<p align="center"><img src="mode-emploi/pause.png" width="400" alt="Timer en pause"></p>

Le chronomètre repart de zéro à chaque reprise : il montre le segment en cours. Les compteurs, eux, cumulent tout.

### Ajouter un commentaire

Tape une note dans **Libellé du job en cours** puis **Entrée** : elle est attachée au job en cours (par exemple « Maquette validée avec le client »). Les commentaires apparaissent dans la feuille de temps, sous le job du jour.

### Arrêter

**STOP** en fin de journée. Si tu oublies, ce n'est pas grave :

- avec Claude Code, le timer s'arrête seul après 30 minutes sans activité, à l'heure de la dernière activité ;
- un timer resté ouvert jusqu'au lendemain est signalé à l'ouverture de l'appli : tu choisis l'heure de fin.

### Depuis le terminal

Tout se fait aussi avec la commande `tk`, dans le repo du client (ou en le demandant à Claude Code) :

```sh
tk start "Site vitrine : création workflow"   # démarrer (sans argument : reprend le dernier job)
tk pause                                      # pause, puis reprise
tk new-job "Référentiel : analyse"            # changer de job
tk comment "Maquette validée"                 # commentaire sur le job en cours
tk stop                                       # arrêter
tk status                                     # où j'en suis
```

## 6. Avec Claude Code : le suivi automatique

Si les hooks sont installés (case cochée à la configuration), Claude Code tient le timer à jour sans que tu y penses :

- **à l'ouverture d'une session**, une notification macOS te prévient si le timer est arrêté ;
- **chaque message et chaque action de Claude** comptent comme de l'activité, même pendant une longue tâche que Claude mène seul ;
- **après 30 minutes sans activité**, le timer s'arrête à l'heure de la dernière activité, avec une notification « Timer arrêté à 18h12 » : aucun temps fantôme n'est compté ;
- **à la fin de la session**, le timer est arrêté et un résumé est ajouté sous le job (« Session Claude Code : 23 messages, 14 fichiers modifiés ») ; le texte des messages n'est jamais repris ;
- **les tokens** consommés sont relevés au fil de l'eau, par jour et par job.

Les hooks n'écrivent rien dans la conversation : ils ne coûtent aucun token. En bas de la fenêtre, « ∿ Hooks actifs · activité il y a 2 min » confirme qu'ils fonctionnent.

Un timer démarré à la main pour du travail hors Claude Code (réunion, appel) n'est jamais arrêté automatiquement.

> Pas de notification ? macOS les attribue à **Éditeur de script** : vérifie **Réglages Système › Notifications › Éditeur de script**. Détails dans [`AIDE.md`](../timekeeper/AIDE.md#autoriser-les-notifications).

## 7. Surveiller le forfait

La jauge se remplit au fil du mois. Le repère orange marque 80 %. Une fois ce seuil passé, un bandeau l'indique avec le temps qu'il reste :

<p align="center"><img src="mode-emploi/alerte-forfait.png" width="400" alt="Alerte à 80 % du forfait"></p>

Une notification macOS est envoyée à 80 %, puis à 100 %, une seule fois par mois (même si tu travailles sur plusieurs Mac). Au-delà de 100 %, la jauge devient orange et le bandeau affiche le dépassement.

Pour changer de forfait (renégociation, nouveau contrat), passe par les [paramètres](#11-les-paramètres) : le nouveau forfait s'applique à partir du mois en cours, les mois passés ne changent pas.

## 8. Le mode minimal

L'icône **⌃** réduit la fenêtre à une barre fine, à garder dans un coin de l'écran :

<p align="center"><img src="mode-emploi/mode-minimal.png" width="420" alt="Mode minimal"></p>

On y voit l'état (pastille de couleur), le job, le chronomètre, un bouton pause / reprise et **⌄** pour revenir à la fenêtre complète. L'appli s'en souvient pour ce repo.

## 9. Exporter la feuille de temps

**EXPORT** écrit (ou réécrit) la feuille de temps du mois en cours dans le dossier `timesheets/` du repo. Un bandeau confirme l'export ; **✕** le ferme :

<p align="center"><img src="mode-emploi/export.png" width="400" alt="Export du mois"></p>

L'export se fait aussi tout seul quand tu fermes la fenêtre ou que tu quittes l'appli. Dans un terminal : `tk export` (mois en cours) ou `tk export 2026-10` (un mois passé).

Deux fichiers sont produits.

### `AAAA-MM.xlsx` : la feuille de temps à remettre au client

L'onglet **Récapitulatif** (A4 portrait) : les informations du dossier, la synthèse du mois (prévu, effectué, écart, consommation du forfait) et la répartition par projet et par job :

<p align="center"><img src="mode-emploi/excel-recapitulatif.png" width="640" alt="Feuille de temps : onglet Récapitulatif"></p>

L'onglet **Détail** (A4 paysage) : une bande par jour travaillé avec son total, puis une ligne par job, avec les commentaires :

<p align="center"><img src="mode-emploi/excel-detail.png" width="800" alt="Feuille de temps : onglet Détail"></p>

Toutes les sommes sont des formules : si tu corriges une durée à la main dans Excel, les totaux suivent. Attention : le fichier est **réécrit à chaque export**. Pour le retoucher, travaille sur une copie.

### `AAAA-MM.md` : le journal de travail

Pour toi : jour par jour, le temps par job, les commentaires, **les commits Git du jour**, les résumés de session Claude Code et les tokens, puis le récapitulatif du forfait :

```markdown
### Jeudi 26 novembre 2026 | Total jour 5h00
- Site vitrine : création workflow = 2h00
  - Maquette validée avec le client
  - Session Claude Code : 18 messages, 6 fichiers modifiés (workflow.py, sources.yml, README.md, +3)
- Référentiel des procédures : analyse de l'existant = 3h00

*Commits :*
- `a1b2c3d` Workflow de veille : collecte des sources
```

## 10. Corriger une erreur

Les corrections se font dans le terminal, dans le repo du client. On commence par afficher les segments du jour, avec leur heure de début :

```sh
tk log                       # aujourd'hui
tk log --day 2026-11-24      # un autre jour
```

Puis on corrige le segment par son heure de début :

```sh
tk edit 09:00 --start 08:30 --end 10:00             # changer les heures
tk edit 09:00 --job "Site vitrine : maquette"       # changer le job
tk edit 09:00 --delete                              # supprimer le segment
tk edit --add --start 14:00 --end 15:15 --job "Appel client"   # ajouter un oubli
tk stop --at 18:00                                  # arrêter un timer oublié, à 18h00
```

Rien n'est jamais effacé : chaque correction s'ajoute au journal, et tous les totaux sont recalculés. Pense à refaire **EXPORT** si la feuille de temps du mois est déjà sortie.

## 11. Les paramètres

L'icône **⚙** ouvre les paramètres du repo :

<p align="center"><img src="mode-emploi/parametres.png" width="408" alt="Paramètres du repo"></p>

- **Dossier** : nom du client et date de départ.
- **Forfait mensuel** : jours (par quarts) et heures par jour. Un changement s'applique à partir du mois en cours.
- **Claude Code** : installer ou retirer les hooks de ce repo, activer le battement de cœur (qui permet l'arrêt automatique) et régler le délai d'inactivité.
- **Langue** : français ou anglais, pour l'appli, la commande `tk`, les notifications et les exports. Le choix vaut pour tout le Mac.
- **Suivi** : **Ne plus suivre ce repo** le met de côté (réversible avec **Fichier › Réactiver le suivi d'un repo...**).

**Enregistrer** pour valider, **Annuler** pour revenir sans rien changer.

## 12. Travailler sur plusieurs Mac

Les données voyagent avec le repo du client, par Git :

1. en arrivant sur un Mac : `git pull` ;
2. en partant : `git commit` puis `git push` (Time Keeper ne fait jamais de commit ni de push à ta place).

Un timer resté ouvert sur un autre Mac est signalé (« timer resté ouvert sur MacBook ») : tu choisis l'heure de fin.

## 13. Mises à jour

Rien ne s'installe tout seul. L'appli vérifie au démarrage puis une fois par jour, et affiche un bandeau si une nouvelle version existe.

L'icône **⬆** (ou **Aide › Mettre à jour...**) ouvre la fenêtre **À propos** :

<p align="center"><img src="mode-emploi/a-propos.png" width="460" alt="À propos et mise à jour"></p>

Le bouton change selon l'étape : **Mettre à jour** vérifie, **Installer la mise à jour** installe, **Relancer Time Keeper** termine. Dans un terminal : `tk update`.

## 14. Questions fréquentes

**J'ai oublié d'arrêter le timer hier soir.**
À l'ouverture, l'appli propose de le clôturer : l'heure proposée est celle de la dernière activité connue, modifiable. Dans un terminal : `tk stop --at 18:00`.

**J'ai travaillé sans lancer le timer.**
Ajoute le segment après coup : `tk edit --add --start 14:00 --end 15:15 --job "…"` (avec `--day 2026-11-24` pour un autre jour).

**J'ai cliqué sur EXPORT mais je ne trouve pas le fichier.**
Il est dans le dossier `timesheets/` **du repo ouvert dans la fenêtre** : le chemin est affiché sous le nom du client. Si ce n'est pas le bon repo, ouvre le bon avec **Fichier › Repos récents**.

**J'ai mis en forme la feuille Excel et l'export a tout effacé.**
Le fichier est réécrit à chaque export (et à la fermeture de l'appli). Travaille toujours sur une copie.

**Puis-je suivre plusieurs clients en même temps ?**
Oui : une fenêtre par repo (**Fichier › Ouvrir un repo...**, ⌘O). Chaque repo a son propre timer et son propre forfait.

**Où est l'aide complète ?**
Dans l'appli : **Aide › Aide de Time Keeper** (⌘?). Dans un terminal : `tk aide`. En ligne : [`AIDE.md`](../timekeeper/AIDE.md).
