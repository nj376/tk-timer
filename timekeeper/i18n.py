"""Traduction FR / EN, bibliothèque standard uniquement (utilisée aussi par les hooks).

Les textes sont écrits en français dans le code et passent par `tr()`, qui renvoie la
traduction anglaise si la langue active est l'anglais. Les variables s'écrivent {nom}.
Un test vérifie que chaque texte passé à `tr()` a sa traduction dans `EN`.

Langue active, par ordre de priorité : variable d'environnement TK_LANG, préférence
enregistrée (commutateur de l'appli, `tk lang`), langue du système, anglais par défaut.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

LANGS = ("fr", "en")
PREFS = Path.home() / "Library" / "Application Support" / "timekeeper" / "prefs.json"
_lang: str | None = None


def saved_lang() -> str | None:
    try:
        v = json.loads(PREFS.read_text(encoding="utf-8")).get("lang")
    except (OSError, ValueError, AttributeError):
        return None
    return v if v in LANGS else None


def lang() -> str:
    global _lang
    if _lang is None:
        env = os.environ.get("TK_LANG", "")
        loc = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or ""
        _lang = env if env in LANGS else saved_lang() or ("fr" if loc.startswith("fr") else "en")
    return _lang


def set_lang(value: str, save: bool = True) -> None:
    """Change la langue active ; `save` l'enregistre pour l'appli, la CLI et les hooks de ce Mac."""
    global _lang
    if value not in LANGS:
        raise ValueError(value)
    _lang = value
    if save:
        PREFS.parent.mkdir(parents=True, exist_ok=True)
        PREFS.write_text(json.dumps({"lang": value}) + "\n", encoding="utf-8")


def tr(text: str, **kw) -> str:
    s = EN.get(text, text) if lang() == "en" else text
    return s.format(**kw) if kw else s


def num(x) -> str:
    """7.5 -> « 7,5 » en français, « 7.5 » en anglais."""
    s = f"{x:g}"
    return s.replace(".", ",") if lang() == "fr" else s


JOURS = {"fr": ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"],
         "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}
MOIS = {"fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
               "septembre", "octobre", "novembre", "décembre"],
        "en": ["January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December"]}

EN: dict[str, str] = {
    # --- CLI : aide argparse
    "Time keeper : suivi du temps par repo.": "Time keeper: time tracking per repo.",
    "commande": "command",
    "AAAA-MM-JJ": "YYYY-MM-DD",
    "AAAA-MM": "YYYY-MM",
    "configurer le repo courant": "set up the current repo",
    "démarrer (ou reprendre)": "start (or resume)",
    "pause / reprise": "pause / resume",
    "arrêter": "stop",
    "heure de fin (timer resté ouvert)": "end time (timer left running)",
    "changer de job": "switch job",
    "commenter le job en cours": "comment on the current job",
    "état et compteurs": "status and counters",
    "générer timesheets/AAAA-MM.md et .xlsx": "generate timesheets/YYYY-MM.md and .xlsx",
    "segments d'une journée": "segments of a day",
    "corriger, supprimer ou ajouter un segment": "fix, delete or add a segment",
    "heure de début affichée par tk log": "start time shown by tk log",
    "afficher / modifier les paramètres": "show / change settings",
    "installer les hooks Claude Code": "install the Claude Code hooks",
    "retirer les hooks du time keeper": "remove the time keeper hooks",
    "ouvrir l'appli sur le repo courant": "open the app on the current repo",
    "créer /Applications/Time Keeper.app": "create /Applications/Time Keeper.app",
    "version installée et mises à jour": "installed version and updates",
    "guide d'utilisation": "user guide",
    "langue : fr ou en": "language: fr or en",
    "ne jamais suivre ce repo": "never track this repo",
    "réactiver le suivi": "track this repo again",
    # --- CLI : messages
    "Saisie interrompue.": "Input interrupted.",
    "Jobs déjà utilisés (Tab pour compléter) :": "Jobs already used (Tab to complete):",
    "Job (Projet : activité) : ": "Job (Project : activity): ",
    "Job vide.": "Empty job.",
    "Heure refusée « {s} » : format HH:MM.": "Time rejected \"{s}\": format HH:MM.",
    "Repo écarté (.timekeeper-ignore). Pour le suivre à nouveau : tk unignore.":
        "Repo ignored (.timekeeper-ignore). To track it again: tk unignore.",
    "Repo non configuré : lancez tk init (ou tk ignore pour ne jamais le suivre).":
        "Repo not set up: run tk init (or tk ignore to never track it).",
    "Ligne {n} de timelog.jsonl illisible, ignorée.": "Line {n} of timelog.jsonl unreadable, skipped.",
    " sur {host}": " on {host}",
    "Timer resté ouvert{where} depuis le {start} ({job}). Dernière activité : {last}.":
        "Timer left running{where} since {start} ({job}). Last activity: {last}.",
    "Réglez-le avec : tk stop --at HH:MM": "Settle it with: tk stop --at HH:MM",
    "Heure de fin à retenir [{t}] : ": "End time to keep [{t}]: ",
    "Cette heure est dans le futur.": "That time is in the future.",
    "✓ Clôturé : {job} à {end} ({dur})": "✓ Closed: {job} at {end} ({dur})",
    "✓ Clôturé : {job} ({dur})": "✓ Closed: {job} ({dur})",
    "Déjà en cours sur « {job} ». Pour changer : tk new-job \"…\".":
        "Already running on \"{job}\". To switch: tk new-job \"…\".",
    "▶ Déjà en cours : {job}": "▶ Already running: {job}",
    "▶ Démarré : {job}": "▶ Started: {job}",
    "▶ Repris : {job}": "▶ Resumed: {job}",
    "Aucun job : précisez-le, ex. tk start \"Projet : activité\".":
        "No job: give one, e.g. tk start \"Project : activity\".",
    "⏸ En pause : {job} ({dur})": "⏸ Paused: {job} ({dur})",
    "Timer arrêté : rien à mettre en pause. tk start pour démarrer.":
        "Timer stopped: nothing to pause. tk start to start.",
    "Timer déjà arrêté.": "Timer already stopped.",
    "{at} n'est pas entre le début ({start}) et maintenant.": "{at} is not between the start ({start}) and now.",
    "■ Arrêté : {job} ({dur})": "■ Stopped: {job} ({dur})",
    " à {end}": " at {end}",
    "■ Arrêté (était en pause) : {job}": "■ Stopped (was paused): {job}",
    "Job manquant : tk new-job \"Projet : activité\".": "Missing job: tk new-job \"Project : activity\".",
    "✓ Job courant : {job}. tk start pour démarrer.": "✓ Current job: {job}. tk start to start.",
    "Aucun job en cours : rien à commenter.": "No current job: nothing to comment on.",
    "Commentaire : ": "Comment: ",
    "Commentaire vide : tk comment \"texte\".": "Empty comment: tk comment \"text\".",
    "✓ Commentaire ajouté à : {job}": "✓ Comment added to: {job}",
    " depuis {t}": " since {t}",
    "● en cours": "● running",
    "❚❚ en pause": "❚❚ paused",
    "○ arrêté": "○ stopped",
    "Dossier": "Client",
    "État": "Status",
    "Aujourd'hui": "Today",
    "alerte à {t}": "alert at {t}",
    "écart {t}": "gap {t}",
    " / {plan} ({pct} %)  ": " / {plan} ({pct}%)  ",
    "Ce mois": "This month",
    "Depuis {d}": "Since {d}",
    "actifs": "active",
    ", dernière activité {t}": ", last activity {t}",
    "non installés (tk install-hooks)": "not installed (tk install-hooks)",
    "Date refusée « {s} » : format AAAA-MM-JJ.": "Date rejected \"{s}\": format YYYY-MM-DD.",
    "en cours": "running",
    "  Aucun segment.": "  No segment.",
    "✓ timesheets/{f} mis à jour ({n} {days}, {dur})": "✓ timesheets/{f} updated ({n} {days}, {dur})",
    "jour": "day",
    "jours": "days",
    "Aucun segment ne commence à {t} le {day} (voir tk log --day).":
        "No segment starts at {t} on {day} (see tk log --day).",
    "Plusieurs segments commencent à {t} : corrigez-les dans le journal.":
        "Several segments start at {t}: fix them in the log.",
    "C'est le segment en cours : arrêtez-le d'abord (tk stop).":
        "This is the running segment: stop it first (tk stop).",
    "⚠ Chevauche {start} → {end} ({job}) : ce temps sera compté deux fois.":
        "⚠ Overlaps {start} → {end} ({job}): this time will be counted twice.",
    "Usage : tk edit --add [--day J] --start HH:MM --end HH:MM --job \"…\"":
        "Usage: tk edit --add [--day D] --start HH:MM --end HH:MM --job \"…\"",
    "La fin doit être après le début.": "The end must be after the start.",
    "✓ Segment ajouté : {start} → {end} {job}": "✓ Segment added: {start} → {end} {job}",
    "Usage : tk edit HH:MM [--day J] (--start HH:MM --end HH:MM --job \"…\" | --delete) ou tk edit --add …":
        "Usage: tk edit HH:MM [--day D] (--start HH:MM --end HH:MM --job \"…\" | --delete) or tk edit --add …",
    "✓ Segment supprimé : {start} {job}": "✓ Segment deleted: {start} {job}",
    "Rien à corriger : précisez --start, --end, --job ou --delete.":
        "Nothing to fix: give --start, --end, --job or --delete.",
    "✓ Segment corrigé : {start} → {end} {job}": "✓ Segment fixed: {start} → {end} {job}",
    "Le nom du dossier est obligatoire.": "The client name is required.",
    "depuis {m} : pas de forfait": "from {m}: no monthly plan",
    "depuis {m} : {d} j × {h} h = {total} par mois, alerte à {alert}":
        "from {m}: {d} d × {h} h = {total} per month, alert at {alert}",
    "Repo écarté (.timekeeper-ignore). tk unignore d'abord.": "Repo ignored (.timekeeper-ignore). tk unignore first.",
    "Repo déjà configuré. Pour modifier : tk config.": "Repo already set up. To change it: tk config.",
    "Configuration du time keeper dans {root}": "Setting up the time keeper in {root}",
    "Nom du dossier": "Client name",
    "Date de départ (AAAA-MM-JJ)": "Start date (YYYY-MM-DD)",
    "Jours de forfait par mois (par quarts, 0 = aucun)": "Plan days per month (in quarters, 0 = none)",
    "Heures par jour": "Hours per day",
    "Délai d'inactivité (min)": "Idle timeout (min)",
    "✓ Dossier « {nom} » configuré dans {root}": "✓ Client \"{nom}\" set up in {root}",
    "  Forfait {line}": "  Plan {line}",
    "Installer les hooks Claude Code ? [O/n] ": "Install the Claude Code hooks? [Y/n] ",
    "  Hooks Claude Code non installés (tk install-hooks pour les installer).":
        "  Claude Code hooks not installed (tk install-hooks to install them).",
    "--depuis s'utilise avec --jours ou --heures.": "--from goes with --days or --hours.",
    "✓ Paramètres enregistrés.": "✓ Settings saved.",
    "Départ": "Start",
    "Forfait": "Plan",
    "Inactivité": "Idle",
    "Battement": "Heartbeat",
    "activé": "on",
    "désactivé": "off",
    ".claude/settings.json illisible : corrigez-le, il n'a pas été modifié.":
        ".claude/settings.json unreadable: fix it, it was not modified.",
    "✓ Hooks Claude Code installés dans .claude/settings.json": "✓ Claude Code hooks installed in .claude/settings.json",
    "Hooks Claude Code déjà installés.": "Claude Code hooks already installed.",
    "✓ Hooks du time keeper retirés.": "✓ Time keeper hooks removed.",
    "Aucun hook du time keeper à retirer.": "No time keeper hook to remove.",
    "Appli graphique non installée sur ce Mac. Installez l'extra : pipx install --force 'timekeeper[gui] @ git+…'":
        "Desktop app not installed on this Mac. Install the extra: pipx install --force 'timekeeper[gui] @ git+…'",
    "✓ Time Keeper ouvert sur {root}": "✓ Time Keeper opened on {root}",
    "✓ {app} créé (à relancer après un déplacement de pipx : tk install-app).":
        "✓ {app} created (run tk install-app again if pipx moves).",
    "✓ Langue : français (appli, CLI et hooks de ce Mac)": "✓ Language: English (app, CLI and hooks on this Mac)",
    "Langue : français. Pour changer : tk lang en": "Language: English. To change: tk lang fr",
    "✓ Repo écarté : {root} (tk unignore pour réactiver)": "✓ Repo ignored: {root} (tk unignore to track it again)",
    "✓ Suivi réactivé : {root}": "✓ Tracking again: {root}",
    " (tk init pour configurer)": " (tk init to set it up)",
    # --- Validation (store)
    "Valeur refusée « {s} » : jours par mois = un nombre par quarts uniquement (ex. 7, 7,25, 7,5 ou 7,75 ; 0 = pas de forfait).":
        "Value rejected \"{s}\": days per month = a number in quarters only (e.g. 7, 7.25, 7.5 or 7.75; 0 = no plan).",
    "Valeur refusée « {s} » : heures par jour = un entier entre 1 et 24.":
        "Value rejected \"{s}\": hours per day = a whole number from 1 to 24.",
    "Valeur refusée « {s} » : délai d'inactivité = un nombre entier de minutes (≥ 1).":
        "Value rejected \"{s}\": idle timeout = a whole number of minutes (≥ 1).",
    "Mois refusé « {s} » : format AAAA-MM.": "Month rejected \"{s}\": format YYYY-MM.",
    # --- Export
    "# Time sheet {nom} : {month}": "# Time sheet {nom}: {month}",
    "### {day} | Total jour {t}": "### {day} | Day total {t}",
    "*Commits :*": "*Commits:*",
    "## Récapitulatif de {month}": "## Summary for {month}",
    "- Heures prévues au forfait : {t}": "- Hours planned: {t}",
    "- Heures effectuées : {t}": "- Hours worked: {t}",
    "- Écart au forfait : {t}": "- Gap to plan: {t}",
    "Date": "Date",
    "Projet": "Project",
    "Activité": "Activity",
    "Durée": "Duration",
    "Total": "Total",
    "Détail": "Details",
    "LANGUE": "LANGUAGE",
    "Langue de l'appli, de la CLI et des exports": "Language of the app, the CLI and the exports",
    "S'applique tout de suite, pour tout ce Mac.": "Applies right away, for this whole Mac.",
    "*Tokens Claude Code :*": "*Claude Code tokens:*",
    "- Tokens Claude Code du mois : {t}": "- Claude Code tokens this month: {t}",
    "{p} : {t} (depuis le début : {c})": "{p}: {t} (since the start: {c})",
    "{i} en entrée, {o} en sortie": "{i} in, {o} out",
    "{t} aujourd'hui · {m} ce mois · {a} au total (entrée / sortie)": "{t} today · {m} this month · {a} in total (in / out)",
    "Tokens Claude Code : entrée / sortie": "Claude Code tokens: in / out",
    "« Shaping Ethical AI | L'IA dans tous ses états », la chronique qui explore ce que l'IA change dans nos têtes et dans nos vies. {url}":
        "\"Shaping Ethical AI | L'IA dans tous ses états\", the column exploring what AI changes in our minds and in our lives. {url}",
    "Général": "General",
    ", premier mois au prorata : {t}": ", first month pro rata: {t}",
    "Commentaire": "Comment",
    "Consommation du forfait": "Plan usage",
    "Document généré le": "Document generated on",
    "Forfait mensuel": "Monthly plan",
    "Heures": "Hours",
    "Informations": "Information",
    "Jours ({h}h)": "Days ({h}h)",
    "Jours travaillés": "Days worked",
    "Part": "Share",
    "Pas de forfait": "No plan",
    "Période": "Period",
    "Relevé du temps passé, généré par TK Time Keeper le {d}": "Time statement, generated by TK Time Keeper on {d}",
    "Répartition par projet et par job": "Breakdown by project and job",
    "Synthèse du mois": "Month overview",
    "Total du mois": "Month total",
    "du {a} au {b}": "from {a} to {b}",
    "{d} jours × {h} h = {t}": "{d} days × {h} h = {t}",
    "Récapitulatif": "Summary",
    "Heures prévues au forfait": "Hours planned",
    "Heures effectuées": "Hours worked",
    "Écart au forfait": "Gap to plan",
    # --- Hooks et notifications
    "Timer arrêté à {t}": "Timer stopped at {t}",
    "{nom} : aucune activité depuis {n} min. Le segment a été clôturé à votre dernière action. Relancez avec START.":
        "{nom}: no activity for {n} min. The segment was closed at your last action. Restart with START.",
    "{title} faute d'activité ({nom}).": "{title}, no activity ({nom}).",
    "Forfait {nom} à {pct} %": "Plan {nom} at {pct}%",
    "Reste {t}.": "{t} left.",
    "Écart {t}.": "Gap {t}.",
    "{done} sur {plan} en {month}. {rest}": "{done} of {plan} in {month}. {rest}",
    "{d} à {t}": "{d} at {t}",
    "{n} message": "{n} message",
    "{n} messages": "{n} messages",
    "{n} fichier modifié": "{n} file changed",
    "{n} fichiers modifiés": "{n} files changed",
    "Session Claude Code : {parts}": "Claude Code session: {parts}",
    "Time keeper arrêté · {nom}": "Time keeper stopped · {nom}",
    "Session Claude Code ouverte, aucun timer en cours. Lancez tk start ou START dans l'appli.":
        "Claude Code session open, no timer running. Run tk start or START in the app.",
    "Timer resté ouvert · {nom}": "Timer left running · {nom}",
    "Depuis le {start}{where}. Réglez-le : tk stop --at HH:MM": "Since {start}{where}. Settle it: tk stop --at HH:MM",
    # --- Mises à jour
    "Impossible de vérifier les mises à jour : {e}": "Cannot check for updates: {e}",
    "Nouvelle version disponible ({c}).": "New version available ({c}).",
    "Installation de développement : mettez à jour avec git pull.": "Development install: update with git pull.",
    "pipx introuvable sur ce Mac.": "pipx not found on this Mac.",
    "Échec de la mise à jour : {e}": "Update failed: {e}",
    "Pour réinstaller : pipx install --force 'timekeeper[gui] @ git+{url}'":
        "To reinstall: pipx install --force 'timekeeper[gui] @ git+{url}'",
    "Pour l'installer : tk update": "To install it: tk update",
    "⬆ Nouvelle version disponible ({c}) : installation…": "⬆ New version available ({c}): installing…",
    "✓ Mise à jour installée. Relancez l'appli si elle est ouverte.": "✓ Update installed. Restart the app if it is open.",
    "installer la dernière version, s'il y en a une": "install the latest version, if there is one",
    "Mettre à jour": "Update",
    "Mettre à jour…": "Update…",
    "Mettre à jour...": "Update...",
    "Installation en cours… (jusqu'à une minute)": "Installing… (up to a minute)",
    "Installer la mise à jour": "Install the update",
    "✓ Mise à jour installée.": "✓ Update installed.",
    "Relancer Time Keeper": "Restart Time Keeper",
    "Time Keeper est à jour.": "Time Keeper is up to date.",
    "Commit installé inconnu : vérification impossible.": "Installed commit unknown: cannot check.",
    "branche main introuvable": "main branch not found",
    "GitHub ne répond pas": "GitHub is not responding",
    "git indisponible": "git unavailable",
    # --- Appli
    " (pas de forfait)": " (no plan)",
    "0 jour : pas de forfait, le suivi du temps continue.": "0 days: no plan, time is still tracked.",
    "Forfait : <b>{total} par mois</b>, alerte à {alert}.<br>{month} au prorata : <b>{prorata}</b> ({n} jours ouvrés sur {m}).":
        "Plan: <b>{total} per month</b>, alert at {alert}.<br>{month} pro rata: <b>{prorata}</b> ({n} of {m} working days).",
    "● En cours": "● Running",
    "❚❚ En pause": "❚❚ Paused",
    "○ Arrêté": "○ Stopped",
    "Nouveau job": "New job",
    "Projet : activité": "Project : activity",
    "JOBS DÉJÀ UTILISÉS": "JOBS ALREADY USED",
    "Annuler": "Cancel",
    "Valider": "OK",
    "Configurer un repo": "Set up a repo",
    "Choisir...": "Choose...",
    "Date de départ": "Start date",
    "Jours de forfait par mois": "Plan days per month",
    "Arrêt auto après inactivité (min)": "Auto stop after idle time (min)",
    "Installer les hooks Claude Code": "Install the Claude Code hooks",
    "Sera créé dans le repo": "Will be created in the repo",
    "2 lignes dans .gitignore": "2 lines in .gitignore",
    "Configurer": "Set up",
    "Choisir le repo": "Choose the repo",
    "Choisissez un dossier existant.": "Choose an existing folder.",
    ".claude/settings.json illisible : hooks non installés (fichier laissé intact).":
        ".claude/settings.json unreadable: hooks not installed (file left untouched).",
    "Paramètres": "Settings",
    "DOSSIER": "CLIENT",
    "FORFAIT MENSUEL": "MONTHLY PLAN",
    "Jours par mois (par quarts)": "Days per month (in quarters)",
    "Heures par jour (entier)": "Hours per day (whole)",
    "Battement de cœur (arrêt auto)": "Heartbeat (auto stop)",
    "SUIVI": "TRACKING",
    "Ne plus suivre ce repo": "Stop tracking this repo",
    "Crée un fichier .timekeeper-ignore à la racine du repo. Réversible à tout moment.":
        "Creates a .timekeeper-ignore file at the repo root. Reversible at any time.",
    "Enregistrer": "Save",
    "Soit {total} par mois, alerte à {alert} (80 %). Premier mois au prorata des jours ouvrés. ":
        "That is {total} per month, alert at {alert} (80%). First month pro rata of working days. ",
    "0 jour : pas de forfait, le suivi du temps continue. Un changement s'applique à partir du mois en cours.":
        "0 days: no plan, time is still tracked. A change applies from the current month.",
    "Hooks installés dans ce repo": "Hooks installed in this repo",
    "Hooks non installés": "Hooks not installed",
    "Désinstaller": "Uninstall",
    "Installer": "Install",
    ".claude/settings.json illisible : rien n'a été modifié.": ".claude/settings.json unreadable: nothing was changed.",
    "Mode minimal": "Minimal mode",
    "JOB EN COURS": "CURRENT JOB",
    "Libellé du job en cours": "Current job description",
    "Ex. : maquette validée avec le client (Entrée pour ajouter)":
        "E.g. mockup approved by the client (Enter to add)",
    "Ne jamais suivre ce repo": "Never track this repo",
    "« Ne jamais suivre » crée .timekeeper-ignore à la racine : la question ne sera plus posée, sur aucun Mac.":
        "\"Never track\" creates .timekeeper-ignore at the root: you won't be asked again, on any Mac.",
    "Ce repo est écarté": "This repo is ignored",
    "Ce repo n'est pas suivi": "This repo is not tracked",
    "contient .timekeeper-ignore : le time keeper l'ignore.": "contains .timekeeper-ignore: the time keeper ignores it.",
    "n'a pas encore de time keeper. Voulez-vous le configurer ?": "has no time keeper yet. Do you want to set it up?",
    "Réactiver le suivi": "Track again",
    "Lecture impossible : {e}": "Cannot read: {e}",
    "Ligne(s) {n} de timelog.jsonl illisible(s), ignorée(s).": "Line(s) {n} of timelog.jsonl unreadable, skipped.",
    "Aucun job": "No job",
    "erreur git": "git error",
    "Aucun job : NEW JOB ou START pour en choisir un": "No job: NEW JOB or START to pick one",
    "▶  REPRENDRE": "▶  RESUME",
    "Depuis le {d}": "Since {d}",
    "Forfait {month} · {d} j × {h} h": "Plan {month} · {d} d × {h} h",
    "{done} / {plan} · {pct} %": "{done} / {plan} · {pct}%",
    "Alerte à 80 % ({alert}). Écart actuel : {gap}": "Alert at 80% ({alert}). Current gap: {gap}",
    "⚠ Forfait de {month} à {pct} % : ": "⚠ {month} plan at {pct}%: ",
    "reste {t}.": "{t} left.",
    "dépassement de {t}.": "{t} over.",
    " · activité à l'instant": " · activity just now",
    " · activité il y a {n} min": " · activity {n} min ago",
    " · dernière activité {t}": " · last activity {t}",
    "∿ Hooks actifs{ago}": "∿ Hooks active{ago}",
    "Journal occupé (une commande tk attend une réponse). Réessayez.":
        "Log busy (a tk command is waiting for an answer). Try again.",
    "Timer resté ouvert": "Timer left running",
    "Le timer est resté ouvert{where} depuis le {start}": "The timer was left running{where} since {start}",
    "Heure de fin à retenir (par défaut : dernière activité connue) :": "End time to keep (default: last known activity):",
    "Plus tard": "Later",
    "Clôturer": "Close",
    "Aucun job pour l'instant : le décompte démarrera sur celui-ci.": "No job yet: the count will start on this one.",
    "Le segment en cours sera clôturé et le décompte repartira sur ce job.":
        "The running segment will be closed and the count will restart on this job.",
    "Le timer est arrêté : START lancera le décompte sur ce job.": "The timer is stopped: START will count on this job.",
    "Aide de Time Keeper": "Time Keeper Help",
    "À propos de Time Keeper": "About Time Keeper",
    "Suivi du temps par dossier client : CLI tk, hooks Claude Code et application macOS.":
        "Time tracking per client folder: tk CLI, Claude Code hooks and macOS app.",
    "Distribué sous licence MIT.": "Released under the MIT License.",
    "Fermer": "Close",
    "Vérification en cours…": "Checking…",
    "Bienvenue dans Time Keeper": "Welcome to Time Keeper",
    "Choisissez le repo client à suivre. L'application rouvrira ensuite automatiquement le dernier repo utilisé.":
        "Choose the client repo to track. The app will then reopen the last repo used automatically.",
    "REPOS RÉCENTS": "RECENT REPOS",
    "Configurer un repo...": "Set up a repo...",
    "Ouvrir un repo...": "Open a repo...",
    "Fichier": "File",
    "Repos récents": "Recent repos",
    "Réactiver le suivi d'un repo...": "Track a repo again...",
    "Aide": "Help",
    "Aucun": "None",
    "Ouvrir un repo": "Open a repo",
    "Réactiver le suivi d'un repo": "Track a repo again",
}
