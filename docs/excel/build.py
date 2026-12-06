"""Régénère docs/excel/exemple-2026-11-ACME.xlsx : un mois fictif exporté par tk.

    .venv/bin/python docs/excel/build.py
"""
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from timekeeper import engine as E, i18n
from timekeeper.export import write_month

S = "Site vitrine : création workflow"
R = "Référentiel des procédures : analyse de l'existant"
N = "Référentiel des procédures : nouveau référentiel"
DAYS = [   # jour de novembre, [(job, début, fin, commentaires)]
    (2, [(R, "09:00", "12:00", []), (S, "14:00", "16:30", ["Premier jet des flux"])]),
    (3, [(R, "09:00", "12:30", []), (N, "14:00", "16:00", [])]),
    (5, [(S, "09:30", "12:15", ["Schéma validé avec le client"]), ("Appel client", "14:00", "14:45", [])]),
    (9, [(N, "09:00", "14:00", []), (S, "15:00", "16:00", [])]),
    (12, [(N, "09:00", "13:00", ["Réunion de cadrage avec la direction qualité", "Compte rendu envoyé"]),
          ("Appel client", "14:00", "14:30", [])]),
    (17, [(S, "09:00", "11:30", []), (N, "13:30", "16:30", [])]),
    (19, [(R, "09:00", "13:35", [])]),
    (24, [(N, "08:30", "14:00", []), (S, "15:00", "15:45", [])]),
    (26, [(S, "09:00", "11:00", ["Maquette validée avec le client"]), (R, "11:00", "14:00", [])]),
]
CFG = {"nom": "ACME", "date_depart": "2026-09-01",
       "forfaits": [{"depuis": "2026-09", "jours": 7.5, "heures_par_jour": 7}]}

events = []
for day, jobs in DAYS:
    for job, a, b, comments in jobs:
        ts = lambda hm: f"2026-11-{day:02d}T{hm}:00+01:00"   # noqa: E731
        events.append({"ts": ts(a), "event": "START", "job": job})
        events += [{"ts": ts(a), "event": "COMMENT", "job": job, "text": c} for c in comments]
        events.append({"ts": ts(b), "event": "STOP"})

i18n.set_lang("fr", save=False)
with tempfile.TemporaryDirectory() as tmp:
    md, _, _ = write_month(Path(tmp), CFG, E.replay(events), 2026, 11,
                           datetime.fromisoformat("2026-12-05T10:00:00+01:00"))
    out = Path(__file__).with_name("exemple-2026-11-ACME.xlsx")
    shutil.copyfile(md.with_suffix(".xlsx"), out)
print(f"✓ {out}")
