"""Moteur de calcul : time log -> segments -> compteurs et forfait.

Module pur : aucune lecture de fichier, aucune interface. Toutes les vues
(CLI, appli, export) passent par ici, rien n'est stocké en double.
"""
from __future__ import annotations

import calendar
import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from fractions import Fraction

from . import i18n

EN_COURS, PAUSE, ARRETE = "en_cours", "pause", "arrete"


# --- Jobs -------------------------------------------------------------------

def normalize_job(s: str) -> str:
    """Fusionne les espaces superflus et normalise le premier « : »."""
    s = " ".join(s.split())
    if ":" in s:
        projet, activite = s.split(":", 1)
        s = f"{projet.strip()} : {activite.strip()}".strip()
    return s


def short_job(job: str) -> str:
    """L'activité seule, pour les messages courts."""
    return job.split(" : ", 1)[1] if " : " in job else job


# --- Dates et durées --------------------------------------------------------

def parse_ts(s: str) -> datetime:
    """Horodatage ISO 8601 -> datetime dans le fuseau local du Mac qui lit."""
    return datetime.fromisoformat(s).astimezone()


def local_midnight(d: date) -> datetime:
    return datetime.combine(d, time()).astimezone()


def at_time(d: date, hhmm: time) -> datetime:
    return datetime.combine(d, hhmm).astimezone()


def round_minutes(seconds: float) -> int:
    """Arrondi à la minute la plus proche, 30 s vers le haut."""
    return int((seconds + 30) // 60)


def fmt_hm(minutes: int) -> str:
    return f"{minutes // 60}h{minutes % 60:02d}"


def fmt_ecart(minutes: int) -> str:
    return ("+" if minutes >= 0 else "-") + fmt_hm(abs(minutes))


def fmt_hms(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


# Noms des jours et des mois en dur (i18n) : les dates ne dépendent pas de la locale du système.

def month_name(month: int) -> str:
    return i18n.MOIS[i18n.lang()][month - 1]


def fr_date(d: date) -> str:
    """Date longue dans la langue active : « Jeudi 26 novembre 2026 » / « Thursday 26 November 2026 »."""
    day = i18n.JOURS[i18n.lang()][d.weekday()]
    return f"{day[0].upper()}{day[1:]} {d.day} {month_name(d.month)} {d.year}"


def fr_month(year: int, month: int) -> str:
    return f"{month_name(month)} {year}"


# --- Rejeu du journal -------------------------------------------------------

@dataclass
class Segment:
    job: str
    start: datetime          # identifiant du segment (avant découpage à minuit)
    end: datetime | None     # None = segment en cours


@dataclass
class State:
    status: str = ARRETE
    job: str | None = None
    since: datetime | None = None          # début du segment en cours ou de la pause
    current: Segment | None = None         # segment en cours
    segments: list[Segment] = field(default_factory=list)
    comments: list[tuple[datetime, str, str, str]] = field(default_factory=list)   # ts, job, texte, source
    alerts: set[tuple[str, int]] = field(default_factory=set)
    jobs: list[str] = field(default_factory=list)   # jobs connus, ordre d'apparition
    last_ts: datetime | None = None
    last_host: str | None = None
    tokens: dict[date, dict[str, list[int]]] = field(default_factory=dict)   # jour -> job -> [entrée, sortie]
    token_upto: dict[str, datetime] = field(default_factory=dict)   # session -> dernière réponse comptée


def replay(events: list[dict]) -> State:
    """Rejoue les événements dans l'ordre du fichier (pas triés par ts)."""
    st = State()
    corrections = []

    def know(job):
        if job and job not in st.jobs:
            st.jobs.append(job)

    def open_(ts):
        st.current = Segment(st.job, ts, None)
        st.segments.append(st.current)
        st.status, st.since = EN_COURS, ts

    def close(ts):
        # Une heure de fin antérieure au début est ramenée au début.
        st.current.end = max(ts, st.current.start)
        st.current = None

    for e in events:
        ts, kind = parse_ts(e["ts"]), e["event"]
        st.last_ts, st.last_host = ts, e.get("host")
        if kind in ("START", "RESUME"):
            if kind == "START" and e.get("job") and st.status == ARRETE:
                st.job = e["job"]
                know(st.job)
            if st.status != EN_COURS and st.job:
                open_(ts)
        elif kind == "PAUSE":
            if st.status == EN_COURS:
                close(ts)
                st.status, st.since = PAUSE, ts
        elif kind in ("STOP", "AUTO_STOP"):
            if st.status == EN_COURS:
                close(ts)
            st.status, st.since = ARRETE, None
        elif kind == "NEW_JOB":
            if st.status == EN_COURS:
                close(ts)
            st.job = e["job"]
            know(st.job)
            if st.status != ARRETE:   # en cours ou en pause : repart sur le nouveau job
                open_(ts)
        elif kind == "COMMENT":
            st.comments.append((ts, e.get("job") or st.job, e["text"], e.get("source", "")))
        elif kind == "CORRECTION":
            corrections.append(e)
        elif kind == "ALERT":
            st.alerts.add((e["month"], int(e["level"])))
        elif kind == "TOKENS":
            try:
                t = st.tokens.setdefault(date.fromisoformat(e["day"]), {}).setdefault(e["job"], [0, 0])
                t[0] += int(e["in"])
                t[1] += int(e["out"])
                upto = parse_ts(e["upto"])
                st.token_upto[e["session"]] = max(upto, st.token_upto.get(e["session"], upto))
            except (KeyError, ValueError, TypeError):
                continue

    segs = st.segments
    for c in corrections:
        try:
            if c["action"] == "add":
                segs.append(Segment(c["job"], parse_ts(c["start"]), parse_ts(c["end"])))
                know(c["job"])
                continue
            target = parse_ts(c["target"])
            i = next(i for i, s in enumerate(segs) if s.start == target and s.end is not None)
            old = segs.pop(i)
            if c["action"] == "replace":
                segs.insert(i, Segment(c.get("job") or old.job,
                                       parse_ts(c["start"]), parse_ts(c["end"])))
                know(c.get("job"))
        except (KeyError, ValueError, StopIteration):
            continue  # correction mal formée ou cible absente : ignorée
    st.segments = sorted((s for s in segs if s.end is None or s.end > s.start),
                         key=lambda s: s.start)
    return st


# --- Compteurs --------------------------------------------------------------

def pieces(seg: Segment, now: datetime):
    """Découpe un segment à minuit : (jour, début, fin) pour chaque morceau."""
    a, b = seg.start, seg.end or now
    while a < b:
        cut = min(b, local_midnight(a.date() + timedelta(days=1)))
        yield a.date(), a, cut
        a = cut


def day_lines(segments: list[Segment], now: datetime) -> dict[date, dict[str, int]]:
    """Minutes arrondies par (jour × job), jobs dans l'ordre de première apparition."""
    secs: dict[date, dict[str, float]] = defaultdict(dict)
    for seg in segments:
        for d, a, b in pieces(seg, now):
            secs[d][seg.job] = secs[d].get(seg.job, 0) + (b - a).total_seconds()
    return {d: {j: round_minutes(s) for j, s in jobs.items()}
            for d, jobs in sorted(secs.items())}


@dataclass
class Totals:
    today: int
    month: int
    all: int


def totals(lines: dict[date, dict[str, int]], today: date) -> Totals:
    """Totaux = sommes des lignes arrondies (la somme des lignes égale le total)."""
    per_day = {d: sum(j.values()) for d, j in lines.items()}
    return Totals(
        today=per_day.get(today, 0),
        month=sum(m for d, m in per_day.items() if (d.year, d.month) == (today.year, today.month)),
        all=sum(per_day.values()),
    )


def month_total(lines: dict[date, dict[str, int]], year: int, month: int) -> int:
    return sum(sum(j.values()) for d, j in lines.items() if (d.year, d.month) == (year, month))


# --- Tokens Claude Code -----------------------------------------------------

def job_at(segments: list[Segment], ts: datetime) -> str | None:
    """Job du segment en cours à `ts`, sinon du dernier commencé avant (segments triés)."""
    job = None
    for s in segments:
        if s.start > ts:
            break
        job = s.job
    return job


def token_totals(tokens: dict[date, dict[str, list[int]]], today: date) -> dict[str, list[int]]:
    """[entrée, sortie] pour aujourd'hui, le mois en cours et depuis le début."""
    out = {"today": [0, 0], "month": [0, 0], "all": [0, 0]}
    for d, jobs in tokens.items():
        keys = ["all"] + (["month"] if (d.year, d.month) == (today.year, today.month) else [])
        for k in keys + (["today"] if d == today else []):
            for i in (0, 1):
                out[k][i] += sum(v[i] for v in jobs.values())
    return out


def fmt_tokens(n: int) -> str:
    """950 · 418 k · 1,2 M."""
    if n < 1000:
        return str(n)
    if n < 1_000_000:
        return f"{round(n / 1000)} k"
    return i18n.num(round(n / 1_000_000, 1)) + " M"


# --- Forfait ----------------------------------------------------------------

def workdays(first: date, last: date) -> int:
    """Jours ouvrés (lundi à vendredi) entre deux dates incluses. Fériés ignorés en V1."""
    return sum(1 for n in range((last - first).days + 1)
               if (first + timedelta(days=n)).weekday() < 5)


def period_for(config: dict, year: int, month: int) -> dict | None:
    """Dernière période de forfait commencée au plus tard ce mois-ci."""
    ym = f"{year:04d}-{month:02d}"
    started = [p for p in config["forfaits"] if p["depuis"] <= ym]
    return max(started, key=lambda p: p["depuis"]) if started else None


def planned_minutes(config: dict, year: int, month: int) -> int | None:
    """Forfait du mois en minutes, au prorata le premier mois. None = pas de forfait."""
    p = period_for(config, year, month)
    if not p or not p["jours"]:
        return None
    depart = date.fromisoformat(config["date_depart"])
    if (year, month) < (depart.year, depart.month):
        return None
    minutes = Fraction(p["jours"]) * p["heures_par_jour"] * 60
    if (year, month) == (depart.year, depart.month):
        last = date(year, month, calendar.monthrange(year, month)[1])
        minutes = minutes * workdays(depart, last) / workdays(date(year, month, 1), last)
    return math.floor(minutes + Fraction(1, 2))


def percent(done: int, planned: int) -> int:
    return done * 100 // planned
