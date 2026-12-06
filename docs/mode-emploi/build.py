"""Régénère les captures d'écran du mode d'emploi : français (docs/mode-emploi/*.png) ou
anglais (docs/user-guide/*.png, argument « en »).

    QT_QPA_PLATFORM=offscreen QT_SCALE_FACTOR=2 .venv/bin/python docs/mode-emploi/build.py [en]

Hors écran : aucune fenêtre de l'appli n'apparaît. Les deux images de la feuille de temps sont
rendues par Microsoft Excel (ouvert un instant) puis pdf2png.swift. Données fictives (dossier
ACME, 26 novembre 2026), dans un repo temporaire ; réglages Qt isolés (organisation « timekeeper-captures ») :
les repos récents et la langue de l'appli réelle ne sont pas touchés.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QApplication

from timekeeper import engine as E, gui, hooks, i18n, store, version, xlsx
from timekeeper.export import render_xlsx

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
LANG = sys.argv[1] if len(sys.argv) > 1 else "fr"
OUT = HERE if LANG == "fr" else ROOT / "docs/user-guide"
TZ = "+01:00"
T = {   # données de démo, dans la langue des captures
    "fr": {"S": "Site vitrine : création workflow", "R": "Référentiel des procédures : analyse de l'existant",
           "N": "Référentiel des procédures : nouveau référentiel", "call": "Appel client",
           "c1": "Premier jet des flux", "c2": "Schéma validé avec le client",
           "c3": "Réunion de cadrage avec la direction qualité", "c4": "Compte rendu envoyé",
           "c5": "Maquette validée avec le client", "c6": "Relecture des procédures avec la qualité"},
    "en": {"S": "Website : workflow design", "R": "Procedures handbook : current state review",
           "N": "Procedures handbook : new handbook", "call": "Client call",
           "c1": "First draft of the flows", "c2": "Diagram approved by the client",
           "c3": "Kick-off meeting with the quality team", "c4": "Minutes sent",
           "c5": "Mockup approved by the client", "c6": "Procedures reviewed with the quality team"},
}[LANG]
S, R, N = T["S"], T["R"], T["N"]
DAYS = [   # (mois, jour, [(job, début, fin, commentaires)])
    (9, 15, [(R, "09:00", "13:00", []), (S, "14:00", "17:30", [])]),
    (9, 22, [(R, "09:00", "12:30", []), (S, "13:30", "17:00", [])]),
    (10, 6, [(R, "09:00", "13:00", []), (S, "14:00", "18:00", [])]),
    (10, 13, [(N, "09:00", "12:00", []), (S, "13:00", "17:15", [])]),
    (10, 20, [(N, "09:00", "13:00", []), (R, "14:00", "17:00", [])]),
    (11, 2, [(R, "09:00", "12:00", []), (S, "14:00", "16:30", [T["c1"]])]),
    (11, 3, [(R, "09:00", "12:30", []), (N, "14:00", "16:00", [])]),
    (11, 5, [(S, "09:30", "12:15", [T["c2"]]), (T["call"], "14:00", "14:45", [])]),
    (11, 9, [(N, "09:00", "14:00", []), (S, "15:00", "16:00", [])]),
    (11, 12, [(N, "09:00", "13:00", [T["c3"], T["c4"]]), (T["call"], "14:00", "14:30", [])]),
    (11, 17, [(S, "09:00", "11:30", []), (N, "13:30", "16:30", [])]),
    (11, 24, [(N, "08:30", "14:00", []), (S, "15:00", "15:45", [])]),
]
CFG = {"nom": "ACME", "date_depart": "2026-09-01",
       "forfaits": [{"depuis": "2026-09", "jours": 7.5, "heures_par_jour": 7}]}
DEMO = "~/clients/acme"


def ts(month: int, day: int, hm: str) -> str:
    return f"2026-{month:02d}-{day:02d}T{hm}:00{TZ}"


def history() -> list[dict]:
    ev = []
    for month, day, jobs in DAYS:
        for job, a, b, comments in jobs:
            ev.append({"ts": ts(month, day, a), "event": "START", "job": job})
            ev += [{"ts": ts(month, day, a), "event": "COMMENT", "job": job, "text": c} for c in comments]
            ev.append({"ts": ts(month, day, b), "event": "STOP"})
        ev.append({"ts": ts(month, day, "18:00"), "event": "TOKENS", "session": f"s{month}{day}",
                   "day": f"2026-{month:02d}-{day:02d}", "job": jobs[0][0], "in": 2_400_000, "out": 21_000})
    return ev


class Demo:
    """Repo fictif : on y écrit le journal, on fixe l'heure, on capture."""

    def __init__(self, tmp: Path):
        self.root = tmp / "acme"
        self.root.mkdir()
        self.repo = store.Repo(self.root)

    def setup(self, events: list[dict], now: str, cfg=CFG):
        self.repo.init({**store.new_config(cfg["nom"], cfg["date_depart"], 7.5, 7, 30), **cfg})
        with self.repo.log_path.open("a", encoding="utf-8") as f:
            for e in events:
                f.write(store.json.dumps(e, ensure_ascii=False) + "\n")
        set_now(now)

    def heartbeat(self, minutes_ago: int):
        self.repo.heartbeat_path.touch()
        t = (store.now() - timedelta(minutes=minutes_ago)).timestamp()
        os.utime(self.repo.heartbeat_path, (t, t))


def mono(size: int, bold: bool = False) -> QFont:
    """Hors écran, Qt ne trouve pas la police à chasse fixe du système et compte 96 ppp au lieu
    des 72 de macOS : on reprend Menlo, en pixels, comme dans l'appli."""
    f = QFont("Menlo")
    f.setPixelSize(size)
    f.setBold(bold)
    return f


def set_now(iso: str):
    t = datetime.fromisoformat(iso)
    store.now = lambda: t


def settle(qapp, w=None):
    for _ in range(5):
        qapp.processEvents()
    if w is not None and hasattr(w, "fit"):
        w.fit()
        qapp.processEvents()


def save(widget, name: str, qapp):
    """Capture du widget, bordure fine et coins arrondis (lisible sur fond clair comme sombre)."""
    settle(qapp, widget)
    p = widget.grab()
    dpr = p.devicePixelRatio()
    out = QPixmap(p.size())
    out.setDevicePixelRatio(dpr)
    out.fill(Qt.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.Antialiasing)
    w, h = p.width() / dpr, p.height() / dpr
    painter.setBrush(Qt.NoBrush)
    path = QPainterPath()
    path.addRoundedRect(0.5, 0.5, w - 1, h - 1, 10, 10)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, p)
    painter.setClipping(False)
    painter.setPen(QColor("#D9D6CF"))
    painter.drawPath(path)
    painter.end()
    out.save(str(OUT / f"{name}.png"))
    print(f"✓ {name}.png")


def excel():
    """Les deux onglets de l'export, rendus par Excel lui-même (export PDF, puis une image par page).

    Quick Look ne sait pas afficher les durées [h]"h"mm : seul Excel donne un rendu fidèle.
    Excel est sandboxé : il ne lit et n'écrit que dans son conteneur.
    """
    box = Path.home() / "Library/Containers/com.microsoft.Excel/Data/tk-captures"
    box.mkdir(parents=True, exist_ok=True)
    try:
        sheets, _ = render_xlsx(CFG, E.replay(history()), 2026, 11, datetime.fromisoformat(f"2026-11-30T18:00:00{TZ}"))
        book, pdf = box / "ACME-2026-11.xlsx", box / "ACME-2026-11.pdf"
        xlsx.write(book, sheets)
        subprocess.run(["osascript", "-e", f"""tell application "Microsoft Excel"
            set wb to open workbook workbook file name (POSIX file "{book}" as text)
            save as active sheet of wb filename (POSIX file "{pdf}" as text) file format PDF file format
            close wb saving no
        end tell"""], check=True, capture_output=True)
        subprocess.run(["swift", str(HERE / "pdf2png.swift"), str(pdf), str(box / "page")], check=True)
        for i, name in ((1, "excel-recapitulatif"), (2, "excel-detail")):
            crop(QImage(str(box / f"page{i}.png"))).save(str(OUT / f"{name}.png"))
            print(f"✓ {name}.png")
    finally:
        shutil.rmtree(box, ignore_errors=True)


def crop(img: QImage) -> QImage:
    """Page A4 -> contenu seul : coupe au plus grand blanc (avant le pied de page), marges égales."""
    flat = QImage(img.size(), QImage.Format_RGB32)   # transparent -> blanc (sinon compté comme encre)
    flat.fill(Qt.white)
    painter = QPainter(flat)
    painter.drawImage(0, 0, img)
    painter.end()
    img = flat
    small = img.scaledToWidth(300)
    ink = [y for y in range(small.height())
           if any(small.pixelColor(x, y).lightness() < 235 for x in range(0, 300, 2))]
    gaps = [(b - a, a) for a, b in zip(ink, ink[1:])]
    end = max(gaps)[1] if gaps else ink[-1]
    k = img.height() / small.height()
    top, margin = ink[0] * k, 12 * k
    y = max(0, int(top - margin))
    return img.copy(0, y, img.width(), min(img.height() - y, int((end - ink[0]) * k + 2 * margin)))


def main():
    i18n.set_lang(LANG, save=False)
    OUT.mkdir(exist_ok=True)
    version.describe = lambda: tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    hooks.notify = lambda *a: None
    qapp = QApplication(sys.argv[:1])
    qapp.setOrganizationName("timekeeper-captures")
    qapp.setStyleSheet(gui.QSS)
    qapp.setFont(QFontDatabase.systemFont(QFontDatabase.GeneralFont))
    gui.mono = mono
    app = gui.App()
    app.settings.clear()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        demo = Demo(tmp)
        gui.tilde = lambda p: DEMO if Path(p).resolve() == demo.root.resolve() else str(p)

        # 1. Premier lancement
        save(gui.WelcomeWindow(app), "bienvenue", qapp)

        # 2. Configurer un repo
        set_now(f"2026-09-01T09:00:00{TZ}")
        d = gui.ConfigureDialog(None, demo.root)
        d.nom.setText("ACME")
        d.depart.setDate(QDate(2026, 9, 1))
        d.jours.setCurrentIndex(gui.JOURS_CHOIX.index(7.5))
        d.show()
        save(d, "configurer", qapp)
        d.close()

        # 3. Repo pas encore suivi
        w = app.open(demo.root)
        w.resize(gui.WIDTH, 260)
        save(w, "repo-non-suivi", qapp)
        w.close()
        app.windows.clear()

        # 4. Le matin : timer arrêté
        events = history()
        demo.setup(events, f"2026-11-26T08:55:00{TZ}")
        hooks.install_hooks(demo.root)
        demo.heartbeat(3)
        w = app.open(demo.root)
        save(w, "arrete", qapp)

        # 5. Choisir un job
        d = gui.NewJobDialog(w, w.st.jobs, gui.tr("Le timer est arrêté : START lancera le décompte sur ce job."))
        d.edit.setText(S)
        d.show()
        save(d, "nouveau-job", qapp)
        d.close()

        # 6. En cours
        day = [{"ts": ts(11, 26, "09:00"), "event": "START", "job": S},
               {"ts": ts(11, 26, "10:40"), "event": "COMMENT", "job": S, "text": T["c5"]},
               {"ts": ts(11, 26, "11:00"), "event": "NEW_JOB", "job": R},
               {"ts": ts(11, 26, "11:30"), "event": "TOKENS", "session": "s1126", "day": "2026-11-26",
                "job": S, "in": 3_100_000, "out": 27_500}]
        for e in day:
            demo.repo.append({k: v for k, v in e.items() if k != "ts"}, ts=datetime.fromisoformat(e["ts"]))
        set_now(f"2026-11-26T12:12:02{TZ}")
        demo.heartbeat(2)
        w.refresh(force=True)
        save(w, "en-cours", qapp)

        # 7. En pause
        demo.repo.append({"event": "PAUSE"}, ts=datetime.fromisoformat(f"2026-11-26T12:30:00{TZ}"))
        set_now(f"2026-11-26T13:05:00{TZ}")
        demo.heartbeat(1)
        w.refresh(force=True)
        save(w, "pause", qapp)

        # 8. Commentaire et export
        demo.repo.append({"event": "RESUME"}, ts=datetime.fromisoformat(f"2026-11-26T13:30:00{TZ}"))
        set_now(f"2026-11-26T14:40:10{TZ}")
        demo.heartbeat(0)
        w.refresh(force=True)
        w.on_export()
        w.comment.setText(T["c6"])
        save(w, "export", qapp)
        w.notice.hide()
        w.comment.clear()

        # 9. Alerte du forfait (fin de journée, plus de 80 %)
        set_now(f"2026-11-26T19:10:00{TZ}")
        demo.heartbeat(2)
        w.refresh(force=True)
        save(w, "alerte-forfait", qapp)

        # 10. Mode minimal
        set_now(f"2026-11-26T14:40:10{TZ}")
        w.set_minimal(True)
        w.resize(420, 52)
        save(w, "mode-minimal", qapp)
        w.set_minimal(False)

        # 11. Paramètres
        w.show_page("settings")
        w.resize(gui.WIDTH, 760)
        save(w, "parametres", qapp)
        w.show_page("main")

        # 12. À propos et mise à jour
        about = gui.AboutDialog(app)
        about.show()
        save(about, "a-propos", qapp)
        about.close()
        w.close()

    app.settings.clear()
    excel()


if __name__ == "__main__":
    main()
