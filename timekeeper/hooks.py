"""Hooks Claude Code, battement de cœur, arrêt automatique et alertes de forfait.

Bibliothèque standard uniquement, rien de lourd : un hook doit tourner en moins de 150 ms.
`maintain()` est aussi appelée par la CLI (et le sera par l'appli) : le contrôle a lieu
à chaque hook, à chaque commande, sans processus en tâche de fond.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path

from . import engine as E
from . import store
from .i18n import tr
from .store import Repo

COMMAND = "command -v tk >/dev/null 2>&1 && tk hook {} >/dev/null 2>&1; true"
EVENTS = {"SessionStart": "session-start", "UserPromptSubmit": "activity",
          "PostToolUse": "activity", "SessionEnd": "session-end"}
MARK = "tk hook"   # le désinstalleur ne retire que les commandes qui contiennent ceci


# --- Notifications ----------------------------------------------------------

def notify(title: str, text: str) -> None:
    """Notification macOS en texte simple, lancée en arrière-plan sans attendre."""
    def q(s):
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
    try:
        subprocess.Popen(["osascript", "-e", f"display notification {q(text)} with title {q(title)}"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass


# --- Battement de cœur, arrêt auto, alertes ---------------------------------

def reload(repo: Repo) -> E.State:
    return E.replay(repo.read()[0])


def armed(repo: Repo, cfg: dict, st: E.State) -> bool:
    """L'arrêt auto ne s'arme que si un battement a eu lieu pendant le segment en cours."""
    hb = repo.heartbeat()
    return bool(cfg.get("battement_actif", True) and st.current and hb and hb >= st.current.start)


def last_activity(repo: Repo, st: E.State) -> datetime:
    """La plus récente entre le battement local et le dernier événement du journal."""
    return max(filter(None, [st.last_ts, repo.heartbeat()]))


def open_overnight(repo: Repo, cfg: dict, st: E.State, now: datetime) -> bool:
    """Timer resté ouvert depuis un jour précédent sans battement armé : à faire régler par moi."""
    return bool(st.current and st.current.start.date() < now.date() and not armed(repo, cfg, st))


def hm(dt: datetime, now: datetime) -> str:
    """« 18h12 », ou « 30/11 à 18h12 » si ce n'est pas aujourd'hui."""
    t = f"{dt.hour}h{dt.minute:02d}"
    return t if dt.date() == now.date() else tr("{d} à {t}", d=f"{dt:%d/%m}", t=t)


def maintain(repo: Repo, cfg: dict, st: E.State, now: datetime) -> tuple[E.State, list[str]]:
    """Arrêt auto par inactivité puis alertes de forfait. À appeler sous le verrou.

    Renvoie l'état à jour et les messages à afficher (déjà notifiés à macOS).
    """
    msgs = []
    if st.status == E.EN_COURS and armed(repo, cfg, st):
        last = last_activity(repo, st)
        if now - last > timedelta(minutes=cfg["inactivite_min"]):
            repo.append({"event": "AUTO_STOP"}, ts=last)
            title = tr("Timer arrêté à {t}", t=hm(last, now))
            text = tr("{nom} : aucune activité depuis {n} min. Le segment a été clôturé à votre dernière action. Relancez avec START.", nom=cfg["nom"], n=cfg["inactivite_min"])
            notify(title, text)
            msgs.append(tr("{title} faute d'activité ({nom}).", title=title, nom=cfg["nom"]))
            st = reload(repo)

    # Timer oublié depuis la veille non réglé : la nuit fausserait le total, pas d'alerte.
    plan = E.planned_minutes(cfg, now.year, now.month)
    if plan and not open_overnight(repo, cfg, st, now):
        done = E.month_total(E.day_lines(st.segments, now), now.year, now.month)
        ym = f"{now:%Y-%m}"
        new = [lvl for lvl in (80, 100) if done * 100 >= plan * lvl and (ym, lvl) not in st.alerts]
        for lvl in new:
            repo.append({"event": "ALERT", "month": ym, "level": lvl})
        if new:   # 80 et 100 franchis d'un coup : deux ALERT, une seule notification (100 %)
            title = tr("Forfait {nom} à {pct} %", nom=cfg["nom"], pct=new[-1])
            rest = (tr("Reste {t}.", t=E.fmt_hm(plan - done)) if done < plan
                    else tr("Écart {t}.", t=E.fmt_ecart(done - plan)))
            text = tr("{done} sur {plan} en {month}. {rest}", done=E.fmt_hm(done), plan=E.fmt_hm(plan),
                      month=E.month_name(now.month), rest=rest)
            notify(title, text)
            msgs.append(f"{title} : {text}")
            st = reload(repo)
    return st, msgs


def touch_heartbeat(repo: Repo, now: datetime) -> None:
    repo.heartbeat_path.touch()
    os.utime(repo.heartbeat_path, (now.timestamp(), now.timestamp()))


# --- Résumé de session Claude Code -------------------------------------------
# Pendant la session, chaque message et chaque fichier modifié ajoutent une ligne à un petit
# fichier propre au Mac (hors du repo). À la fin de la session, un seul COMMENT résume le tout.

SESSIONS = Path.home() / "Library" / "Caches" / "timekeeper" / "sessions"
EDIT_TOOLS = {"Edit": "file_path", "Write": "file_path", "MultiEdit": "file_path",
              "NotebookEdit": "notebook_path"}


def session_file(payload: dict) -> Path | None:
    sid = re.sub(r"[^\w-]", "", str(payload.get("session_id", "")))
    return SESSIONS / f"{sid}.log" if sid else None


def record(repo: Repo, payload: dict) -> None:
    """Note un message ou un fichier modifié du repo. Ajout seul : sûr même en parallèle."""
    f = session_file(payload)
    event = payload.get("hook_event_name")
    if not f:
        return
    if event == "UserPromptSubmit":
        line = "P"
    elif event == "PostToolUse" and payload.get("tool_name") in EDIT_TOOLS:
        path = (payload.get("tool_input") or {}).get(EDIT_TOOLS[payload["tool_name"]])
        if not path:
            return
        try:
            line = "F\t" + str(Path(path).resolve().relative_to(repo.root.resolve()))
        except ValueError:
            return   # fichier hors du repo
    else:
        return
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def summary(f: Path) -> str | None:
    """« Session Claude Code : 23 messages, 14 fichiers modifiés (a.py, b.py, c.py, +11) »."""
    lines = f.read_text(encoding="utf-8").splitlines()
    prompts = lines.count("P")
    files = Counter(line[2:] for line in lines if line.startswith("F\t"))
    if not prompts and not files:
        return None
    parts = [tr("{n} messages", n=prompts) if prompts > 1 else tr("{n} message", n=prompts)]
    if files:
        top = [p for p, _ in files.most_common(3)]
        more = f", +{len(files) - 3}" if len(files) > 3 else ""
        label = tr("{n} fichiers modifiés", n=len(files)) if len(files) > 1 else tr("{n} fichier modifié", n=1)
        parts.append(f"{label} ({', '.join(top)}{more})")
    return tr("Session Claude Code : {parts}", parts=", ".join(parts))


# Tokens : le hook d'activité relit la fin du transcript (depuis la position mémorisée dans
# un petit fichier propre au Mac) et l'écrit dans le journal au plus toutes les 5 minutes,
# pour ne pas le gonfler ; la fin de session écrit le reste. Sans ce fichier (première fois,
# cache vidé), tout est relu et `upto` écarte ce que le journal contient déjà.
TOKENS_EVERY = 300   # secondes


def usage(paths: list[Path], offsets: dict, skip: set, after: datetime | None, tz):
    """Nouvelles réponses de Claude : ({id: (heure locale, entrée, sortie)}, positions de lecture).

    Entrée = brute + écriture et lecture du cache. Une réponse occupe plusieurs lignes du
    transcript avec le même usage : comptée une fois (par son id, `skip` = déjà comptées).
    Seules les lignes complètes sont lues : une ligne en cours d'écriture le sera la fois suivante.
    """
    seen, new_offsets = {}, {}
    for p in paths:
        start = offsets.get(str(p), 0)
        try:
            with open(p, "rb") as fh:
                fh.seek(start)
                data = fh.read()
        except OSError:
            continue
        end = data.rfind(b"\n") + 1
        new_offsets[str(p)] = start + end
        for line in data[:end].decode("utf-8", "replace").splitlines():
            if '"usage"' not in line:
                continue
            try:
                e = json.loads(line)
                m, u = e["message"], e["message"]["usage"]
                ts = E.parse_ts(e["timestamp"]).astimezone(tz)
                tin = (u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
                       + u.get("cache_read_input_tokens", 0))
                mid = m.get("id") or e["uuid"]
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            if e.get("type") == "assistant" and mid not in skip and (after is None or ts > after):
                seen[mid] = (ts, int(tin), int(u.get("output_tokens", 0)))
    return seen, new_offsets


def flush_tokens(repo: Repo, st: E.State, payload: dict, force: bool = False) -> None:
    """Écrit les tokens de la session (sous-agents compris) par jour et par job. Sous le verrou."""
    sid, tp, f = payload.get("session_id"), payload.get("transcript_path"), session_file(payload)
    if not sid or not tp or not f:
        return
    cache, now = f.with_suffix(".tok"), store.now().timestamp()
    try:
        c = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        c = None
    if c and not force and now - c["flushed"] < TOKENS_EVERY:
        return
    main = Path(tp)
    msgs, offsets = usage([main, *sorted(main.with_suffix("").glob("subagents/*.jsonl"))],
                          c["files"] if c else {}, set(c["ids"]) if c else set(),
                          None if c else st.token_upto.get(sid), store.now().tzinfo)
    agg: dict[tuple, list[int]] = {}
    for ts, tin, tout in msgs.values():
        job = E.job_at(st.segments, ts) or st.job
        if job:
            a = agg.setdefault((ts.date(), job), [0, 0])
            a[0] += tin
            a[1] += tout
    if agg:
        upto = max(ts for ts, _, _ in msgs.values()).isoformat(timespec="seconds")
        for (d, job), (tin, tout) in sorted(agg.items()):
            repo.append({"event": "TOKENS", "session": sid, "day": d.isoformat(), "job": job,
                         "in": tin, "out": tout, "upto": upto})
    ids = ((c["ids"] if c else []) + list(msgs))[-50:]
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"flushed": now, "files": offsets, "ids": ids}), encoding="utf-8")


def clean_sessions(days: int = 7) -> None:
    """Fichiers de sessions interrompues (plantage) : supprimés après quelques jours."""
    limit = time.time() - days * 86400
    for f in SESSIONS.glob("*.*"):
        if f.stat().st_mtime < limit:
            f.unlink(missing_ok=True)


# --- Exécution d'un hook ----------------------------------------------------

def run(name: str) -> None:
    payload = {}
    if not sys.stdin.isatty():
        try:
            payload = json.loads(sys.stdin.read() or "{}")
        except ValueError:
            pass
    repo = Repo(store.find_root(Path(payload.get("cwd") or os.getcwd())))
    if repo.ignored or not repo.configured:
        return
    if name == "activity":
        record(repo, payload)   # avant le verrou : rien n'est perdu si le journal est occupé
    # Verrou non bloquant : si la CLI attend une réponse dans un terminal, on ne bloque pas Claude.
    with repo.locked(blocking=False):
        cfg, now = repo.config(), store.now()
        st, _ = maintain(repo, cfg, reload(repo), now)
        overnight = open_overnight(repo, cfg, st, now)
        if name == "activity":
            # N'arme pas un timer resté ouvert depuis la veille : la nuit serait comptée.
            if st.status == E.EN_COURS and cfg.get("battement_actif", True) and not overnight:
                touch_heartbeat(repo, now)
            try:
                flush_tokens(repo, st, payload)
            except Exception:
                pass
        elif name == "session-start":
            if payload.get("source", "startup") not in ("startup", "resume"):
                return
            if st.status == E.ARRETE:
                notify(tr("Time keeper arrêté · {nom}", nom=cfg["nom"]),
                       tr("Session Claude Code ouverte, aucun timer en cours. Lancez tk start ou START dans l'appli."))
            elif overnight:
                where = (tr(" sur {host}", host=st.last_host)
                         if st.last_host and st.last_host != store.host() else "")
                notify(tr("Timer resté ouvert · {nom}", nom=cfg["nom"]),
                       tr("Depuis le {start}{where}. Réglez-le : tk stop --at HH:MM",
                          start=f"{st.current.start:%d/%m %H:%M}", where=where))
        elif name == "session-end":
            f = session_file(payload)
            if f and f.exists():
                text = summary(f)
                if text and st.job:
                    repo.append({"event": "COMMENT", "job": st.job, "text": text, "source": "claude"})
                f.unlink()
            clean_sessions()
            if payload.get("reason") != "clear" and st.status == E.EN_COURS and not overnight:
                repo.append({"event": "STOP"})
            try:   # en dernier : un transcript illisible ne doit pas empêcher le STOP
                flush_tokens(repo, st, payload, force=True)
            except Exception:
                pass
            if f:
                f.with_suffix(".tok").unlink(missing_ok=True)


def hook_main(name: str) -> int:
    """Toujours silencieux, toujours code 0, même en cas d'erreur."""
    try:
        with open(os.devnull, "w") as dn, redirect_stdout(dn), redirect_stderr(dn):
            run(name)
    except BaseException:
        pass
    return 0


# --- Installation dans .claude/settings.json --------------------------------

def settings_path(root: Path) -> Path:
    return root / ".claude" / "settings.json"


def _load_settings(root: Path) -> dict:
    p = settings_path(root)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _save_settings(root: Path, data: dict) -> None:
    p = settings_path(root)
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _ours(h: dict) -> bool:
    return MARK in str(h.get("command", ""))


def hooks_installed(root: Path) -> bool:
    try:
        data = _load_settings(root)
    except ValueError:
        return False
    return any(_ours(h) for groups in data.get("hooks", {}).values()
               for g in groups for h in g.get("hooks", []))


def install_hooks(root: Path) -> bool:
    """Ajoute nos hooks sans toucher aux autres. Renvoie False s'ils y étaient déjà.

    Un settings.json illisible lève ValueError : on ne l'écrase jamais.
    """
    data = _load_settings(root)
    hooks = data.setdefault("hooks", {})
    changed = False
    for event, name in EVENTS.items():
        groups = hooks.setdefault(event, [])
        if not any(_ours(h) for g in groups for h in g.get("hooks", [])):
            groups.append({"hooks": [{"type": "command", "command": COMMAND.format(name)}]})
            changed = True
    if changed:
        _save_settings(root, data)
    return changed


def uninstall_hooks(root: Path) -> bool:
    """Retire uniquement les commandes qui contiennent « tk hook »."""
    if not settings_path(root).exists():
        return False
    data = _load_settings(root)
    hooks = data.get("hooks", {})
    changed = False
    for event in list(hooks):
        for g in hooks[event]:
            kept = [h for h in g.get("hooks", []) if not _ours(h)]
            changed |= len(kept) != len(g.get("hooks", []))
            g["hooks"] = kept
        hooks[event] = [g for g in hooks[event] if g.get("hooks")]
        if not hooks[event]:
            del hooks[event]
    if not hooks:
        data.pop("hooks", None)
    if changed:
        _save_settings(root, data)
    return changed
