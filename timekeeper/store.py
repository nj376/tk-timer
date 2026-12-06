"""Fichiers d'un repo client : config.json, timelog.jsonl (ajout seul), verrou, .gitignore.

Bibliothèque standard uniquement (les hooks importeront ce module).
"""
from __future__ import annotations

import fcntl
import json
import os
import platform
import re
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from .engine import parse_ts, period_for
from .i18n import tr

GITIGNORE_LINES = [".timekeeper/heartbeat", ".timekeeper/timelog.lock"]


def now() -> datetime:
    return datetime.now().astimezone().replace(microsecond=0)


def host() -> str:
    return platform.node().removesuffix(".local")


def find_root(start: Path) -> Path:
    """Racine du repo : premier parent qui contient .timekeeper, .timekeeper-ignore ou .git."""
    for p in [start, *start.parents]:
        if (p / ".timekeeper").is_dir() or (p / ".timekeeper-ignore").exists() or (p / ".git").exists():
            return p
    return start


# --- Validation de la configuration ----------------------------------------

def parse_jours(s) -> float | int:
    try:
        v = float(str(s).strip().replace(",", "."))
        ok = v >= 0 and (v * 4).is_integer()
    except (ValueError, OverflowError):
        ok = False
    if not ok:
        raise ValueError(tr("Valeur refusée « {s} » : jours par mois = un nombre par quarts uniquement (ex. 7, 7,25, 7,5 ou 7,75 ; 0 = pas de forfait).", s=s))
    return int(v) if v.is_integer() else v


def parse_heures(s) -> int:
    try:
        v = int(str(s).strip())
    except ValueError:
        v = 0
    if not 1 <= v <= 24:
        raise ValueError(tr("Valeur refusée « {s} » : heures par jour = un entier entre 1 et 24.", s=s))
    return v


def parse_inactivite(s) -> int:
    try:
        v = int(str(s).strip())
    except ValueError:
        v = 0
    if v < 1:
        raise ValueError(tr("Valeur refusée « {s} » : délai d'inactivité = un nombre entier de minutes (≥ 1).", s=s))
    return v


def parse_date(s) -> str:
    try:
        return date.fromisoformat(str(s).strip()).isoformat()
    except ValueError:
        raise ValueError(tr("Date refusée « {s} » : format AAAA-MM-JJ.", s=s)) from None


def parse_month(s) -> str:
    s = str(s).strip()
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", s):
        raise ValueError(tr("Mois refusé « {s} » : format AAAA-MM.", s=s))
    return s


def new_config(nom: str, depart: str, jours, heures, inactivite) -> dict:
    return {
        "version": 1,
        "nom": nom,
        "date_depart": depart,
        "forfaits": [{"depuis": depart[:7], "jours": jours, "heures_par_jour": heures}],
        "inactivite_min": inactivite,
        "battement_actif": True,
    }


def set_forfait(config: dict, depuis: str, jours=None, heures=None) -> None:
    """Ajoute (ou remplace, si même mois) une période ; le champ omis reprend la période en vigueur."""
    cur = period_for(config, int(depuis[:4]), int(depuis[5:])) or {"jours": 0, "heures_par_jour": 7}
    p = {"depuis": depuis,
         "jours": cur["jours"] if jours is None else jours,
         "heures_par_jour": cur["heures_par_jour"] if heures is None else heures}
    config["forfaits"] = sorted([q for q in config["forfaits"] if q["depuis"] != depuis] + [p],
                                key=lambda q: q["depuis"])


# --- Repo ------------------------------------------------------------------

class Repo:
    def __init__(self, root: Path):
        self.root = root
        self.dir = root / ".timekeeper"
        self.config_path = self.dir / "config.json"
        self.log_path = self.dir / "timelog.jsonl"
        self.lock_path = self.dir / "timelog.lock"
        self.heartbeat_path = self.dir / "heartbeat"
        self.ignore_path = root / ".timekeeper-ignore"

    @property
    def ignored(self) -> bool:
        return self.ignore_path.exists()

    @property
    def configured(self) -> bool:
        return self.config_path.exists()

    def config(self) -> dict:
        return json.loads(self.config_path.read_text(encoding="utf-8"))

    def save_config(self, config: dict) -> None:
        tmp = self.config_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.config_path)

    def init(self, config: dict) -> None:
        self.dir.mkdir(exist_ok=True)
        (self.root / "timesheets").mkdir(exist_ok=True)
        self.log_path.touch()
        self.save_config(config)
        gi = self.root / ".gitignore"
        text = gi.read_text(encoding="utf-8") if gi.exists() else ""
        missing = [line for line in GITIGNORE_LINES if line not in text.splitlines()]
        if missing:
            sep = "\n" if text and not text.endswith("\n") else ""
            gi.write_text(text + sep + "\n".join(missing) + "\n", encoding="utf-8")

    @contextmanager
    def locked(self, blocking: bool = True):
        """Verrou exclusif tenu pendant tout le cycle lecture -> décision -> écriture.

        Non bloquant (hooks) : lève BlockingIOError si le verrou est déjà pris.
        """
        with open(self.lock_path, "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    def read(self) -> tuple[list[dict], list[int]]:
        """Événements lisibles, et numéros des lignes illisibles (signalées, sans bloquer)."""
        events, bad = [], []
        if not self.log_path.exists():
            return events, bad
        for n, line in enumerate(self.log_path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                e = json.loads(line)
                parse_ts(e["ts"])
                if not isinstance(e["event"], str):
                    raise ValueError
                events.append(e)
            except (ValueError, KeyError, TypeError):
                bad.append(n)
        return events, bad

    def append(self, event: dict, ts: datetime | None = None) -> dict:
        """Ajoute une ligne au journal. À appeler sous self.locked()."""
        e = {"ts": (ts or now()).isoformat(), **event, "host": host()}
        line = json.dumps(e, ensure_ascii=False) + "\n"
        with open(self.log_path, "a+b") as f:
            # Une dernière ligne tronquée (plantage) ne doit pas absorber la nouvelle.
            if f.tell() and (f.seek(-1, os.SEEK_END), f.read(1))[1] != b"\n":
                line = "\n" + line
            f.write(line.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        return e

    def heartbeat(self) -> datetime | None:
        try:
            return datetime.fromtimestamp(self.heartbeat_path.stat().st_mtime).astimezone()
        except FileNotFoundError:
            return None
