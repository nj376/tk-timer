"""CLI `tk`. Sortie en français ou en anglais (i18n), codes de retour : 0 succès, 1 erreur, 2 saisie manquante ou invalide.

Les questions ne sont posées que dans un vrai terminal ; hors terminal (Claude Code),
tout passe par des options.
"""
from __future__ import annotations

import argparse
import sys
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from pathlib import Path

from . import engine as E
from . import hooks, store, version
from .export import write_month
from .i18n import tr
from .store import Repo


class Fail(Exception):
    def __init__(self, msg: str, code: int = 1):
        super().__init__(msg)
        self.msg, self.code = msg, code


def interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def color(s: str, code: str) -> str:
    return f"\033[{code}m{s}\033[0m" if sys.stdout.isatty() else s


GREEN, AMBER = "32", "33"


def warn(msg: str) -> None:
    print(f"! {msg}", file=sys.stderr)


def ask(prompt: str, completions: list[str] | None = None) -> str:
    try:
        import readline
        readline.set_completer_delims("")
        readline.parse_and_bind("bind ^I rl_complete" if "libedit" in (readline.__doc__ or "")
                                else "tab: complete")
        opts = completions or []
        readline.set_completer(
            lambda text, i: ([o for o in opts if o.startswith(text)] + [None])[i])
    except ImportError:
        pass
    try:
        return input(prompt).strip()
    except EOFError:
        raise Fail(tr("Saisie interrompue."), 2) from None


def ask_job(st: E.State, missing: str) -> str:
    if not interactive():
        raise Fail(missing, 2)
    if st.jobs:
        print(tr("Jobs déjà utilisés (Tab pour compléter) :"))
        for j in st.jobs[-10:]:
            print(f"  {j}")
    job = E.normalize_job(ask(tr("Job (Projet : activité) : "), st.jobs))
    if not job:
        raise Fail(tr("Job vide."), 2)
    return job


def parse_hhmm(s: str) -> time:
    try:
        return datetime.strptime(s.strip(), "%H:%M").time()
    except ValueError:
        raise Fail(tr("Heure refusée « {s} » : format HH:MM.", s=s), 2) from None


def after(hhmm: str, start: datetime) -> datetime:
    """Première occurrence de HH:MM à partir de `start` (le jour même ou le lendemain)."""
    t = parse_hhmm(hhmm)
    dt = E.at_time(start.date(), t)
    return dt if dt >= start else E.at_time(start.date() + timedelta(days=1), t)


def short_dt(dt: datetime, ref: date) -> str:
    return dt.strftime("%H:%M") if dt.date() == ref else dt.strftime("%d/%m %H:%M")


def seg_minutes(seg: E.Segment, end: datetime) -> int:
    return E.round_minutes((end - seg.start).total_seconds())


# --- Ouverture d'un repo ----------------------------------------------------

def open_repo() -> Repo:
    repo = Repo(store.find_root(Path.cwd()))
    if repo.ignored:
        raise Fail(tr("Repo écarté (.timekeeper-ignore). Pour le suivre à nouveau : tk unignore."))
    if not repo.configured:
        raise Fail(tr("Repo non configuré : lancez tk init (ou tk ignore pour ne jamais le suivre)."))
    return repo


def load(repo: Repo) -> E.State:
    events, bad = repo.read()
    for n in bad:
        warn(tr("Ligne {n} de timelog.jsonl illisible, ignorée.", n=n))
    return E.replay(events)


def settle_open(repo: Repo, cfg: dict, st: E.State, must: bool) -> E.State:
    """Contrôle de cohérence : timer resté ouvert depuis un jour précédent, battement non armé
    (s'il est armé, l'arrêt auto règle le cas : pas de question).

    Dans un terminal, demande l'heure de fin (défaut : dernière activité connue).
    Hors terminal : simple avertissement, ou refus (code 2) si la commande allait
    clôturer le segment maintenant (`must`), ce qui compterait du temps fantôme.
    """
    t = store.now()
    if not hooks.open_overnight(repo, cfg, st, t):
        return st
    seg = st.current
    last = hooks.last_activity(repo, st)
    where = tr(" sur {host}", host=st.last_host) if st.last_host and st.last_host != store.host() else ""
    msg = tr("Timer resté ouvert{where} depuis le {start} ({job}). Dernière activité : {last}.",
             where=where, start=f"{seg.start:%d/%m %H:%M}", job=E.short_job(seg.job),
             last=f"{last:%d/%m %H:%M}")
    if not interactive():
        hint = msg + " " + tr("Réglez-le avec : tk stop --at HH:MM")
        if must:
            raise Fail(hint, 2)
        warn(hint)
        return st
    print(msg)
    while True:
        s = ask(tr("Heure de fin à retenir [{t}] : ", t=f"{last:%H:%M}"))
        end = last if not s else after(s, seg.start)
        if end <= t:
            break
        print(tr("Cette heure est dans le futur."))
    repo.append({"event": "STOP"}, ts=end)
    print(tr("✓ Clôturé : {job} à {end} ({dur})", job=E.short_job(seg.job), end=f"{end:%d/%m %H:%M}",
             dur=E.fmt_hm(seg_minutes(seg, end))))
    return load(repo)


@contextmanager
def session(must: bool = False):
    """Repo configuré + verrou + état rejoué et contrôlé."""
    repo = open_repo()
    with repo.locked():
        cfg = repo.config()
        st, msgs = hooks.maintain(repo, cfg, load(repo), store.now())
        for m in msgs:
            print(f"⚠ {m}")
        yield repo, settle_open(repo, cfg, st, must)


# --- Commandes de timer -----------------------------------------------------

def cmd_start(a):
    job = E.normalize_job(a.job) if a.job else None
    with session() as (repo, st):
        if st.status == E.EN_COURS:
            if job and job != st.job:
                raise Fail(tr("Déjà en cours sur « {job} ». Pour changer : tk new-job \"…\".", job=st.job))
            print(tr("▶ Déjà en cours : {job}", job=E.short_job(st.job)))
        elif st.status == E.PAUSE:
            if job and job != st.job:
                repo.append({"event": "NEW_JOB", "job": job})
                print(tr("▶ Démarré : {job}", job=E.short_job(job)))
            else:
                repo.append({"event": "RESUME"})
                print(tr("▶ Repris : {job}", job=E.short_job(st.job)))
        else:
            job = job or st.job or ask_job(
                st, tr('Aucun job : précisez-le, ex. tk start "Projet : activité".'))
            repo.append({"event": "START", "job": job})
            print(tr("▶ Démarré : {job}", job=E.short_job(job)))


def cmd_pause(a):
    with session(must=True) as (repo, st):
        if st.status == E.EN_COURS:
            seg = st.current
            repo.append({"event": "PAUSE"})
            print(tr("⏸ En pause : {job} ({dur})", job=E.short_job(seg.job),
                     dur=E.fmt_hm(seg_minutes(seg, store.now()))))
        elif st.status == E.PAUSE:
            repo.append({"event": "RESUME"})
            print(tr("▶ Repris : {job}", job=E.short_job(st.job)))
        else:
            raise Fail(tr("Timer arrêté : rien à mettre en pause. tk start pour démarrer."))


def cmd_stop(a):
    with session(must=not a.at) as (repo, st):
        if st.status == E.ARRETE:
            print(tr("Timer déjà arrêté."))
            return
        ts = None
        if a.at:
            t = store.now()
            ts = after(a.at, st.since)
            if ts > t:
                raise Fail(tr("{at} n'est pas entre le début ({start}) et maintenant.", at=a.at,
                               start=f"{st.since:%d/%m %H:%M}"), 2)
        seg = st.current
        repo.append({"event": "STOP"}, ts=ts)
        if seg:
            end = ts or store.now()
            print(tr("■ Arrêté : {job} ({dur})", job=E.short_job(seg.job), dur=E.fmt_hm(seg_minutes(seg, end)))
                  + (tr(" à {end}", end=f"{end:%d/%m %H:%M}") if ts else ""))
        else:
            print(tr("■ Arrêté (était en pause) : {job}", job=E.short_job(st.job)))


def cmd_new_job(a):
    with session(must=True) as (repo, st):
        job = E.normalize_job(a.job) if a.job else ask_job(
            st, tr('Job manquant : tk new-job "Projet : activité".'))
        if not job:
            raise Fail(tr("Job vide."), 2)
        seg = st.current
        repo.append({"event": "NEW_JOB", "job": job})
        if seg:
            print(tr("✓ Clôturé : {job} ({dur})", job=E.short_job(seg.job),
                     dur=E.fmt_hm(seg_minutes(seg, store.now()))))
        if st.status == E.ARRETE:
            print(tr("✓ Job courant : {job}. tk start pour démarrer.", job=E.short_job(job)))
        else:
            print(tr("▶ Démarré : {job}", job=E.short_job(job)))


def cmd_comment(a):
    with session() as (repo, st):
        if not st.job:
            raise Fail(tr("Aucun job en cours : rien à commenter."))
        text = a.text if a.text is not None else (ask(tr("Commentaire : ")) if interactive() else "")
        text = text.strip()
        if not text:
            raise Fail(tr('Commentaire vide : tk comment "texte".'), 2)
        repo.append({"event": "COMMENT", "job": st.job, "text": text})
        print(tr("✓ Commentaire ajouté à : {job}", job=E.short_job(st.job)))


# --- Lecture ----------------------------------------------------------------

def row(label: str, value: str) -> str:
    return f"{label:<14}{value}"


def cmd_status(a):
    with session() as (repo, st):
        cfg = repo.config()
    t = store.now()
    tot = E.totals(E.day_lines(st.segments, t), t.date())
    since = tr(" depuis {t}", t=short_dt(st.since, t.date())) if st.since else ""
    if st.status == E.EN_COURS:
        etat = color(tr("● en cours"), GREEN) + since
    elif st.status == E.PAUSE:
        etat = color(tr("❚❚ en pause"), AMBER) + since
    else:
        etat = tr("○ arrêté")
    lines = [row(tr("Dossier"), cfg["nom"]), row(tr("État"), etat), row("Job", st.job or "—")]
    if st.current:
        lines.append(row("Segment", E.fmt_hm(int((t - st.current.start).total_seconds()) // 60)))
    lines.append(row(tr("Aujourd'hui"), E.fmt_hm(tot.today)))
    mois = E.fmt_hm(tot.month)
    plan = E.planned_minutes(cfg, t.year, t.month)
    if plan:
        pct = E.percent(tot.month, plan)
        seuil = plan * 80 // 100
        extra = (tr("alerte à {t}", t=E.fmt_hm(seuil)) if tot.month < seuil
                 else tr("écart {t}", t=E.fmt_ecart(tot.month - plan)))
        mois += tr(" / {plan} ({pct} %)  ", plan=E.fmt_hm(plan), pct=pct) + color(extra, AMBER)
    lines.append(row(tr("Ce mois"), mois))
    lines.append(row(tr("Depuis {d}", d=f"{date.fromisoformat(cfg['date_depart']):%d/%m}"), E.fmt_hm(tot.all)))
    tok = E.token_totals(st.tokens, t.date())
    if tok["all"] != [0, 0]:
        f = lambda k: f"{E.fmt_tokens(tok[k][0])} / {E.fmt_tokens(tok[k][1])}"
        lines.append(row("Tokens", tr("{t} aujourd'hui · {m} ce mois · {a} au total (entrée / sortie)",
                                      t=f("today"), m=f("month"), a=f("all"))))
    if hooks.hooks_installed(repo.root):
        hb = repo.heartbeat()
        lines.append(row("Hooks", tr("actifs") + (tr(", dernière activité {t}", t=short_dt(hb, t.date()))
                                                  if hb else "")))
    else:
        lines.append(row("Hooks", tr("non installés (tk install-hooks)")))
    print("\n".join(lines))


def day_arg(s: str | None) -> date:
    if not s:
        return store.now().date()
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise Fail(tr("Date refusée « {s} » : format AAAA-MM-JJ.", s=s), 2) from None


def cmd_log(a):
    day = day_arg(a.day)
    repo = open_repo()
    with repo.locked():
        st = load(repo)
    t = store.now()
    print(E.fr_date(day))
    shown = False
    for seg in st.segments:
        for d, s, e in E.pieces(seg, t):
            if d != day:
                continue
            fin = tr("en cours") if seg.end is None else short_dt(seg.end, day)
            dur = E.fmt_hm(E.round_minutes((e - s).total_seconds()))
            print(f"  {short_dt(seg.start, day):<11} → {fin:<11} {dur:>6}  {seg.job}")
            shown = True
    for ts, job, text, _ in st.comments:
        if ts.date() == day:
            print(f"  {ts:%H:%M}       « {text} » ({E.short_job(job)})")
    lines = E.day_lines(st.segments, t).get(day, {})
    print(f"Total {E.fmt_hm(sum(lines.values()))}" if shown else tr("  Aucun segment."))


def cmd_export(a):
    month = valid(store.parse_month, a.month) if a.month else f"{store.now():%Y-%m}"
    with session() as (repo, st):
        path, days, done = write_month(repo.root, repo.config(), st, int(month[:4]), int(month[5:]),
                                       store.now())
    print(tr("✓ timesheets/{f} mis à jour ({n} {days}, {dur})", f=f"{path.stem}.md + .xlsx", n=days,
             days=tr("jours") if days > 1 else tr("jour"), dur=E.fmt_hm(done)))


def find_segment(st: E.State, day: date, hhmm: str) -> E.Segment:
    t = parse_hhmm(hhmm)
    found = [s for s in st.segments if s.start.date() == day
             and (s.start.hour, s.start.minute) == (t.hour, t.minute)]
    if not found:
        raise Fail(tr("Aucun segment ne commence à {t} le {day} (voir tk log --day).", t=hhmm,
                         day=f"{day:%d/%m/%Y}"), 2)
    if len(found) > 1:
        raise Fail(tr("Plusieurs segments commencent à {t} : corrigez-les dans le journal.", t=hhmm))
    if found[0].end is None:
        raise Fail(tr("C'est le segment en cours : arrêtez-le d'abord (tk stop)."))
    return found[0]


def warn_overlap(st: E.State, start: datetime, end: datetime, skip=None) -> None:
    """Avertit (sans refuser) si [start, end] chevauche un autre segment : temps compté deux fois."""
    t = store.now()
    for s in st.segments:
        if s is not skip and s.start < end and (s.end or t) > start:
            fin = tr("en cours") if s.end is None else f"{s.end:%H:%M}"
            print(tr("⚠ Chevauche {start} → {end} ({job}) : ce temps sera compté deux fois.",
                     start=f"{s.start:%d/%m %H:%M}", end=fin, job=E.short_job(s.job)))


def cmd_edit(a):
    day = day_arg(a.day)
    with session() as (repo, st):
        if a.add:
            if not (a.start and a.end and a.job):
                raise Fail(tr('Usage : tk edit --add [--day J] --start HH:MM --end HH:MM --job "…"'), 2)
            start = E.at_time(day, parse_hhmm(a.start))
            end, job = after(a.end, start), E.normalize_job(a.job)
            if end <= start:
                raise Fail(tr("La fin doit être après le début."), 2)
            warn_overlap(st, start, end)
            repo.append({"event": "CORRECTION", "action": "add", "start": start.isoformat(),
                         "end": end.isoformat(), "job": job})
            print(tr("✓ Segment ajouté : {start} → {end} {job}", start=f"{start:%d/%m %H:%M}",
                     end=f"{end:%H:%M}", job=E.short_job(job)))
            return
        if not a.target:
            raise Fail(tr("Usage : tk edit HH:MM [--day J] (--start HH:MM --end HH:MM --job \"…\" | --delete) ou tk edit --add …"), 2)
        seg = find_segment(st, day, a.target)
        if a.delete:
            repo.append({"event": "CORRECTION", "action": "delete", "target": seg.start.isoformat()})
            print(tr("✓ Segment supprimé : {start} {job}", start=f"{seg.start:%d/%m %H:%M}",
                     job=E.short_job(seg.job)))
            return
        if not (a.start or a.end or a.job):
            raise Fail(tr("Rien à corriger : précisez --start, --end, --job ou --delete."), 2)
        start = E.at_time(seg.start.date(), parse_hhmm(a.start)) if a.start else seg.start
        end = after(a.end, start) if a.end else seg.end
        job = E.normalize_job(a.job) if a.job else seg.job
        if end <= start:
            raise Fail(tr("La fin doit être après le début."), 2)
        warn_overlap(st, start, end, skip=seg)
        repo.append({"event": "CORRECTION", "action": "replace", "target": seg.start.isoformat(),
                     "start": start.isoformat(), "end": end.isoformat(), "job": job})
        print(tr("✓ Segment corrigé : {start} → {end} {job}", start=f"{start:%d/%m %H:%M}",
                 end=f"{end:%H:%M}", job=E.short_job(job)))


# --- Configuration ----------------------------------------------------------

def valid(parse, value):
    try:
        return parse(value)
    except ValueError as e:
        raise Fail(str(e), 2) from None


def field(label: str, value, default, parse):
    """Option fournie, sinon question dans un terminal (avec défaut), sinon défaut."""
    if value is not None:
        return valid(parse, value)
    if not interactive():
        return parse(default)
    while True:
        s = ask(f"{label} [{default}] : ") or str(default)
        try:
            return parse(s)
        except ValueError as e:
            print(e)


def nonempty(s):
    s = str(s).strip()
    if not s:
        raise ValueError(tr("Le nom du dossier est obligatoire."))
    return s


def forfait_line(p: dict) -> str:
    from .i18n import num
    total = int(p["jours"] * p["heures_par_jour"] * 60)
    if not total:
        return tr("depuis {m} : pas de forfait", m=p["depuis"])
    return tr("depuis {m} : {d} j × {h} h = {total} par mois, alerte à {alert}", m=p["depuis"],
              d=num(p["jours"]), h=p["heures_par_jour"], total=E.fmt_hm(total),
              alert=E.fmt_hm(total * 80 // 100))


def cmd_init(a):
    repo = Repo(store.find_root(Path.cwd()))
    if repo.ignored:
        raise Fail(tr("Repo écarté (.timekeeper-ignore). tk unignore d'abord."))
    if repo.configured:
        raise Fail(tr("Repo déjà configuré. Pour modifier : tk config."))
    if interactive():
        print(tr("Configuration du time keeper dans {root}", root=repo.root))
    cfg = store.new_config(
        nom=field(tr("Nom du dossier"), a.nom, repo.root.name, nonempty),
        depart=field(tr("Date de départ (AAAA-MM-JJ)"), a.depart, store.now().date().isoformat(),
                     store.parse_date),
        jours=field(tr("Jours de forfait par mois (par quarts, 0 = aucun)"), a.jours, 0, store.parse_jours),
        heures=field(tr("Heures par jour"), a.heures, 7, store.parse_heures),
        inactivite=field(tr("Délai d'inactivité (min)"), a.inactivite, 30, store.parse_inactivite),
    )
    repo.init(cfg)
    print(tr("✓ Dossier « {nom} » configuré dans {root}", nom=cfg["nom"], root=repo.root))
    print(tr("  Forfait {line}", line=forfait_line(cfg["forfaits"][0])))
    want = a.hooks
    if want is None and interactive():
        want = ask(tr("Installer les hooks Claude Code ? [O/n] ")).lower() not in ("n", "non", "no")
    if want:
        cmd_install_hooks(a)
    else:
        print(tr("  Hooks Claude Code non installés (tk install-hooks pour les installer)."))


def cmd_config(a):
    repo = open_repo()
    cfg = repo.config()
    changed = False
    if a.nom is not None:
        cfg["nom"] = valid(nonempty, a.nom)
        changed = True
    if a.depart is not None:
        cfg["date_depart"] = valid(store.parse_date, a.depart)
        changed = True
    if a.jours is not None or a.heures is not None:
        depuis = valid(store.parse_month, a.depuis) if a.depuis else f"{store.now():%Y-%m}"
        store.set_forfait(cfg, depuis,
                          None if a.jours is None else valid(store.parse_jours, a.jours),
                          None if a.heures is None else valid(store.parse_heures, a.heures))
        changed = True
    elif a.depuis is not None:
        raise Fail(tr("--depuis s'utilise avec --jours ou --heures."), 2)
    if a.inactivite is not None:
        cfg["inactivite_min"] = valid(store.parse_inactivite, a.inactivite)
        changed = True
    if a.battement is not None:
        cfg["battement_actif"] = a.battement == "on"
        changed = True
    if changed:
        repo.save_config(cfg)
        print(tr("✓ Paramètres enregistrés."))
    print(row(tr("Dossier"), cfg["nom"]))
    print(row(tr("Départ"), f"{date.fromisoformat(cfg['date_depart']):%d/%m/%Y}"))
    for i, p in enumerate(cfg["forfaits"]):
        print(row(tr("Forfait") if i == 0 else "", forfait_line(p)))
    print(row(tr("Inactivité"), f"{cfg['inactivite_min']} min"))
    print(row(tr("Battement"), tr("activé") if cfg["battement_actif"] else tr("désactivé")))


def cmd_install_hooks(a):
    repo = open_repo()
    try:
        changed = hooks.install_hooks(repo.root)
    except ValueError:
        raise Fail(tr(".claude/settings.json illisible : corrigez-le, il n'a pas été modifié.")) from None
    print(tr("✓ Hooks Claude Code installés dans .claude/settings.json") if changed
          else tr("Hooks Claude Code déjà installés."))


def cmd_uninstall_hooks(a):
    repo = Repo(store.find_root(Path.cwd()))
    try:
        changed = hooks.uninstall_hooks(repo.root)
    except ValueError:
        raise Fail(tr(".claude/settings.json illisible : corrigez-le, il n'a pas été modifié.")) from None
    print(tr("✓ Hooks du time keeper retirés.") if changed else tr("Aucun hook du time keeper à retirer."))


def gui_missing() -> str:
    return tr("Appli graphique non installée sur ce Mac. Installez l'extra : pipx install --force 'timekeeper[gui] @ git+…'")


def gui_available() -> bool:
    import importlib.util
    return importlib.util.find_spec("PySide6") is not None


def cmd_gui(a):
    """Processus séparé et détaché : rend la main tout de suite."""
    import subprocess
    if not gui_available():
        raise Fail(gui_missing())
    root = store.find_root(Path.cwd())
    subprocess.Popen([sys.executable, "-m", "timekeeper.gui", str(root)], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(tr("✓ Time Keeper ouvert sur {root}", root=root))


INFO_PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Time Keeper</string>
  <key>CFBundleDisplayName</key><string>Time Keeper</string>
  <key>CFBundleIdentifier</key><string>local.timekeeper</string>
  <key>CFBundleExecutable</key><string>timekeeper</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>LSArchitecturePriority</key><array><string>arm64</string><string>x86_64</string></array>
  <key>LSRequiresNativeExecution</key><true/>
</dict></plist>
"""


def cmd_install_app(a):
    """Petit bundle Time Keeper.app qui lance l'appli et demande le repo.

    Dans /Applications ; dans ~/Applications si /Applications n'est pas accessible en écriture.
    """
    import os
    import shlex
    import shutil
    if not gui_available():
        raise Fail(gui_missing())
    perso = Path.home() / "Applications" / "Time Keeper.app"
    base = Path(a.dest) if a.dest else Path("/Applications")
    if not os.access(base, os.W_OK):
        base = perso.parent
    app = base / "Time Keeper.app"
    if app != perso and perso.exists():   # ancien emplacement : pas de doublon
        shutil.rmtree(perso)
    exe = app / "Contents" / "MacOS" / "timekeeper"
    exe.parent.mkdir(parents=True, exist_ok=True)
    (app / "Contents" / "Info.plist").write_text(INFO_PLIST, encoding="utf-8")
    # Un bundle dont l'exécutable est un script est lancé sous Rosetta (x86_64) sur Apple Silicon,
    # et les sous-processus de Python (git, pipx) en héritent : les outils Apple refusent alors de
    # se charger. Info.plist demande le natif ; arch le garantit, seulement sur Apple Silicon
    # (hw.optional.arm64 vaut 1 même sous Rosetta ; le arch d'un Mac Intel ignore « arm64 »).
    py = shlex.quote(sys.executable)
    exe.write_text("#!/bin/sh\n"
                   'if [ "$(/usr/sbin/sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ]; then\n'
                   f'  exec /usr/bin/arch -arm64 {py} -m timekeeper.gui "$@"\n'
                   "fi\n"
                   f'exec {py} -m timekeeper.gui "$@"\n', encoding="utf-8")
    exe.chmod(0o755)
    res = app / "Contents" / "Resources"
    res.mkdir(exist_ok=True)
    shutil.copyfile(Path(__file__).with_name("icon.icns"), res / "icon.icns")
    app.touch()   # le Finder et le Dock relisent l'icône
    print(tr("✓ {app} créé (à relancer après un déplacement de pipx : tk install-app).", app=app))


def cmd_version(a):
    print(f"Time Keeper {version.describe()}")
    c = version.check()
    print(("⚠ " if c.newer or c.error else "✓ ") + c.message())
    if c.newer:
        print(tr("Pour l'installer : tk update"))
    if c.error:
        raise Fail("", 1)


def cmd_update(a):
    """Vérifie, puis installe seulement s'il existe une version plus récente."""
    c = version.check()
    if c.error:
        raise Fail("⚠ " + c.message())
    if not c.newer:
        print("✓ " + c.message())
        return
    print(tr("⬆ Nouvelle version disponible ({c}) : installation…", c=c.remote[:7]))
    err = version.install_update()
    if err:
        raise Fail(err)
    print(tr("✓ Mise à jour installée. Relancez l'appli si elle est ouverte."))


def cmd_aide(a):
    print(version.help_text())


def cmd_lang(a):
    from . import i18n
    if a.lang:
        i18n.set_lang(a.lang)
        print(tr("✓ Langue : français (appli, CLI et hooks de ce Mac)"))
    else:
        print(tr("Langue : français. Pour changer : tk lang en"))


def cmd_ignore(a):
    repo = Repo(store.find_root(Path.cwd()))
    repo.ignore_path.touch()
    print(tr("✓ Repo écarté : {root} (tk unignore pour réactiver)", root=repo.root))


def cmd_unignore(a):
    repo = Repo(store.find_root(Path.cwd()))
    repo.ignore_path.unlink(missing_ok=True)
    print(tr("✓ Suivi réactivé : {root}", root=repo.root)
          + ("" if repo.configured else tr(" (tk init pour configurer)")))


# --- Point d'entrée ---------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="tk", description=tr("Time keeper : suivi du temps par repo."))
    sub = p.add_subparsers(metavar=tr("commande"))
    ymd, ym = tr("AAAA-MM-JJ"), tr("AAAA-MM")

    def cmd(name, func, help, aliases=()):
        sp = sub.add_parser(name, help=help, aliases=list(aliases))
        sp.set_defaults(func=func)
        return sp

    # Options françaises d'origine, avec leur équivalent anglais (même destination).
    OPTS = {"nom": "--name", "depart": "--start-date", "jours": "--days", "heures": "--hours",
            "depuis": "--from", "inactivite": "--idle"}

    def opts(sp, names):
        for o in names:
            sp.add_argument(f"--{o}", OPTS[o], dest=o)

    sp = cmd("init", cmd_init, tr("configurer le repo courant"))
    opts(sp, ("nom", "depart", "jours", "heures", "inactivite"))
    sp.add_argument("--hooks", action=argparse.BooleanOptionalAction)
    cmd("start", cmd_start, tr("démarrer (ou reprendre)")).add_argument("job", nargs="?")
    cmd("pause", cmd_pause, tr("pause / reprise"))
    cmd("stop", cmd_stop, tr("arrêter")).add_argument("--at", metavar="HH:MM",
                                                      help=tr("heure de fin (timer resté ouvert)"))
    cmd("new-job", cmd_new_job, tr("changer de job")).add_argument("job", nargs="?")
    cmd("comment", cmd_comment, tr("commenter le job en cours")).add_argument("text", nargs="?")
    cmd("status", cmd_status, tr("état et compteurs"))
    cmd("export", cmd_export, tr("générer timesheets/AAAA-MM.md et .xlsx")).add_argument(
        "month", nargs="?", metavar=ym)
    cmd("log", cmd_log, tr("segments d'une journée")).add_argument("--day", metavar=ymd)
    sp = cmd("edit", cmd_edit, tr("corriger, supprimer ou ajouter un segment"))
    sp.add_argument("target", nargs="?", metavar="HH:MM", help=tr("heure de début affichée par tk log"))
    sp.add_argument("--day", metavar=ymd)
    sp.add_argument("--start", metavar="HH:MM")
    sp.add_argument("--end", metavar="HH:MM")
    sp.add_argument("--job")
    sp.add_argument("--delete", action="store_true")
    sp.add_argument("--add", action="store_true")
    sp = cmd("config", cmd_config, tr("afficher / modifier les paramètres"))
    opts(sp, ("nom", "depart", "jours", "heures", "depuis", "inactivite"))
    sp.add_argument("--battement", "--heartbeat", dest="battement", choices=["on", "off"])
    cmd("install-hooks", cmd_install_hooks, tr("installer les hooks Claude Code"))
    cmd("uninstall-hooks", cmd_uninstall_hooks, tr("retirer les hooks du time keeper"))
    cmd("gui", cmd_gui, tr("ouvrir l'appli sur le repo courant"))
    cmd("install-app", cmd_install_app, tr("créer /Applications/Time Keeper.app")).add_argument(
        "--dest", help=argparse.SUPPRESS)   # dossier cible (tests)
    cmd("version", cmd_version, tr("version installée et mises à jour"))
    cmd("update", cmd_update, tr("installer la dernière version, s'il y en a une"))
    cmd("aide", cmd_aide, tr("guide d'utilisation"), aliases=["guide"])
    cmd("lang", cmd_lang, tr("langue : fr ou en")).add_argument("lang", nargs="?", choices=["fr", "en"])
    cmd("ignore", cmd_ignore, tr("ne jamais suivre ce repo"))
    cmd("unignore", cmd_unignore, tr("réactiver le suivi"))
    return p


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["hook"]:   # usage interne : avant argparse, toujours silencieux, code 0
        return hooks.hook_main(argv[1] if len(argv) > 1 else "")
    p = build_parser()
    a = p.parse_args(argv)   # erreur de syntaxe : argparse sort avec le code 2
    if not hasattr(a, "func"):
        p.print_help()
        return 0
    try:
        a.func(a)
        return 0
    except Fail as f:
        if f.msg:
            print(f.msg, file=sys.stderr)
        return f.code
    except KeyboardInterrupt:
        return 1


if __name__ == "__main__":
    sys.exit(main())
