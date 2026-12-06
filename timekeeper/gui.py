"""Application graphique Time Keeper (PySide6, extra `timekeeper[gui]`).

Une fenêtre par repo, dans le même processus. Toute la logique vient du moteur, du store
et de hooks.maintain : l'appli ne fait qu'afficher et écrire des événements.
Lancement : `tk gui` (processus détaché) ou `python -m timekeeper.gui [repo ...]`.
"""
from __future__ import annotations

import calendar
import sys
import time
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QDate, QDateTime, QSettings, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFontDatabase, QIcon, QKeySequence, QPainter
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QCompleter, QDateEdit, QDateTimeEdit, QDialog,
    QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QMainWindow, QMenuBar, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSpinBox,
    QStackedWidget, QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from . import engine as E
from . import hooks, i18n, store, version
from .export import write_month
from .i18n import tr
from .store import Repo

GREEN, AMBER, INK, MUTED = "#1F6B4F", "#8A5A00", "#1D1D1B", "#6B6A66"
QSS = f"""
QWidget {{ background: #FAF9F6; color: {INK}; }}
QScrollBar:vertical {{ width: 8px; background: transparent; margin: 0; }}
QScrollBar::handle:vertical {{ background: #D9D6CF; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QComboBox {{ background: white; border: 1px solid #D9D6CF; border-radius: 7px; padding: 6px 8px; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: white; selection-background-color: #E3F0E8;
                              selection-color: {INK}; }}
QFrame#card {{ background: white; border: 1px solid #E4E2DC; border-radius: 10px; }}
QFrame#card QLabel {{ background: transparent; border: none; }}
QFrame#sep {{ background: #E4E2DC; max-height: 1px; }}
QLabel#caption {{ color: {MUTED}; font-size: 11px; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#title {{ font-size: 20px; font-weight: 700; }}
QLabel#banner {{ background: #FBF1DC; color: #7A4F00; border: 1px solid #EBD3A0;
                 border-radius: 8px; padding: 8px; }}
QFrame#notice {{ background: #FBF1DC; border: 1px solid #EBD3A0; border-radius: 8px; }}
QFrame#notice QLabel {{ background: transparent; color: #7A4F00; }}
QToolButton#close {{ background: white; color: #7A4F00; border: 1px solid #EBD3A0; border-radius: 6px;
                     font-size: 15px; font-weight: 700; padding: 0; }}
QToolButton#close:hover {{ background: #F5E3BC; }}
QLabel#info {{ background: #E3F0E8; color: #1F4D3A; border-radius: 8px; padding: 10px; }}
QLabel#box {{ background: #F1EFEA; color: #3A3936; border-radius: 8px; padding: 10px; }}
QPushButton {{ background: white; border: 1px solid #D9D6CF; border-radius: 8px;
               padding: 9px 14px; font-weight: 600; }}
QPushButton:hover {{ background: #F2F0EB; }}
QPushButton:disabled {{ color: #B5B3AD; }}
QPushButton#primary {{ background: {GREEN}; color: white; border: none; }}
QPushButton#amber {{ background: {AMBER}; color: white; border: none; }}
QPushButton#dark {{ background: {INK}; color: white; border: none; }}
QPushButton#danger {{ background: #FBEDEA; color: #9B2C1F; border: 1px solid #F0CFC8; }}
QLineEdit, QSpinBox, QDateEdit, QDateTimeEdit {{ background: white; border: 1px solid #D9D6CF;
               border-radius: 7px; padding: 6px; }}
QLineEdit:focus {{ border: 1px solid {GREEN}; }}
QToolButton {{ border: none; background: transparent; font-size: 16px; padding: 4px; }}
QListWidget {{ background: transparent; border: none; }}
QListWidget::item {{ background: #F6F5F1; border: 1px solid #ECEAE4; border-radius: 7px;
                     padding: 7px; margin: 2px 0; color: {INK}; }}
QListWidget::item:selected {{ border: 1px solid {GREEN}; }}
"""
PILLS = {E.EN_COURS: ("#E3F0E8", GREEN), E.PAUSE: ("#FBF1DC", AMBER), E.ARRETE: ("#EEEDE9", MUTED)}


def pill_text(status: str) -> str:
    return {E.EN_COURS: tr("● En cours"), E.PAUSE: tr("❚❚ En pause"), E.ARRETE: tr("○ Arrêté")}[status]
JOURS_CHOIX = [q / 4 for q in range(0, 4 * 31 + 1)]   # 0 à 31 jours, par quarts


def mono(size: int, bold: bool = False):
    f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    f.setPointSize(size)
    f.setBold(bold)
    return f


def tilde(p: Path) -> str:
    s, home = str(p), str(Path.home())
    return "~" + s[len(home):] if s.startswith(home) else s


def fmt_jours(j) -> str:
    return i18n.num(j)


def label(text="", name=None, wrap=False) -> QLabel:
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


WIDTH = 408                 # largeur par défaut (portable)
GEOM = "fenetre"            # clé de la géométrie enregistrée (ancienne clé : taille d'avant)
QWIDGETSIZE_MAX = 16777215


def card() -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(12, 10, 12, 10)
    return f, lay


def sep() -> QFrame:
    f = QFrame()
    f.setObjectName("sep")
    f.setFixedHeight(1)
    return f


def button(text, name=None, slot=None) -> QPushButton:
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    if slot:
        b.clicked.connect(slot)
    b.setCursor(Qt.PointingHandCursor)
    return b


def restyle(w: QWidget, name: str) -> None:
    w.setObjectName(name)
    w.style().unpolish(w)
    w.style().polish(w)


def spin(lo: int, hi: int, value: int | None = None) -> QSpinBox:
    s = QSpinBox(minimum=lo, maximum=hi)
    s.setButtonSymbols(QSpinBox.NoButtons)
    if value is not None:
        s.setValue(value)
    return s


def jours_combo(value) -> QComboBox:
    """Liste fermée : impossible de saisir une valeur qui ne soit pas un quart."""
    c = QComboBox()
    for j in JOURS_CHOIX:
        c.addItem(fmt_jours(j) + (tr(" (pas de forfait)") if j == 0 else ""), j)
    c.setCurrentIndex(JOURS_CHOIX.index(float(value)) if float(value) in JOURS_CHOIX else 0)
    c.setMaxVisibleItems(16)
    return c


def forfait_info(jours: float, heures: int, depart: date) -> str:
    total = int(jours * heures * 60)
    if not total:
        return tr("0 jour : pas de forfait, le suivi du temps continue.")
    cfg = {"date_depart": depart.isoformat(),
           "forfaits": [{"depuis": depart.isoformat()[:7], "jours": jours, "heures_par_jour": heures}]}
    last = date(depart.year, depart.month, calendar.monthrange(depart.year, depart.month)[1])
    prorata = E.planned_minutes(cfg, depart.year, depart.month)
    month = E.month_name(depart.month)
    return tr("Forfait : <b>{total} par mois</b>, alerte à {alert}.<br>{month} au prorata : <b>{prorata}</b> ({n} jours ouvrés sur {m}).",
              total=E.fmt_hm(total), alert=E.fmt_hm(total * 80 // 100), month=month[0].upper() + month[1:],
              prorata=E.fmt_hm(prorata), n=E.workdays(depart, last),
              m=E.workdays(date(depart.year, depart.month, 1), last))


def to_dt(q: QDateTime) -> datetime:
    return q.toPython().replace(microsecond=0).astimezone()


def from_dt(dt: datetime) -> QDateTime:
    return QDateTime.fromSecsSinceEpoch(int(dt.timestamp()))


# --- Jauge ------------------------------------------------------------------

class Gauge(QWidget):
    """Barre de forfait avec repère à 80 %."""

    def __init__(self):
        super().__init__()
        self.ratio = 0.0
        self.setFixedHeight(12)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), 8
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E9E7E1"))
        p.drawRoundedRect(0, 2, w, h, 4, 4)
        p.setBrush(QColor(GREEN if self.ratio < 1 else AMBER))
        p.drawRoundedRect(0, 2, int(w * min(self.ratio, 1.0)), h, 4, 4)
        p.setBrush(QColor(AMBER))
        p.drawRect(int(w * 0.8) - 1, 0, 2, 12)


# --- Dialogues --------------------------------------------------------------

class NewJobDialog(QDialog):
    def __init__(self, parent, jobs: list[str], subtitle: str):
        super().__init__(parent)
        self.setWindowTitle(tr("Nouveau job"))
        lay = QVBoxLayout(self)
        lay.addWidget(label(tr("Nouveau job"), "title"))
        lay.addWidget(label(subtitle, "muted", wrap=True))
        lay.addWidget(label("<b>" + tr("Projet : activité") + "</b>"))
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(tr("Projet : activité"))
        comp = QCompleter(jobs, self)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        self.edit.setCompleter(comp)
        lay.addWidget(self.edit)
        if jobs:
            lay.addWidget(label(tr("JOBS DÉJÀ UTILISÉS"), "caption"))
            lst = QListWidget()
            lst.addItems(list(reversed(jobs)))   # les plus récents d'abord
            lst.setWordWrap(True)
            lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            lst.itemClicked.connect(lambda it: self.edit.setText(it.text()))
            lst.itemDoubleClicked.connect(lambda it: (self.edit.setText(it.text()), self.accept()))
            lay.addWidget(lst)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(tr("Annuler"), slot=self.reject))
        self.ok = button(tr("Valider"), "primary", self.accept)
        self.ok.setDefault(True)
        row.addWidget(self.ok)
        lay.addLayout(row)
        self.edit.textChanged.connect(lambda t: self.ok.setEnabled(bool(E.normalize_job(t))))
        self.ok.setEnabled(False)
        self.resize(440, 480)

    def job(self) -> str:
        return E.normalize_job(self.edit.text())


class ConfigureDialog(QDialog):
    """Formulaire de la section 3 : même résultat que `tk init`."""

    def __init__(self, parent, root: Path | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("Configurer un repo"))
        self.root = None
        g = QGridLayout(self)
        g.setVerticalSpacing(6)
        g.addWidget(label("<b>Repo</b>"), 0, 0, 1, 2)
        self.path = QLineEdit(tilde(root) if root else "")
        pick = button(tr("Choisir..."), slot=self.choose)
        rowp = QHBoxLayout()
        rowp.addWidget(self.path)
        rowp.addWidget(pick)
        g.addLayout(rowp, 1, 0, 1, 2)
        g.addWidget(label("<b>" + tr("Nom du dossier") + "</b>"), 2, 0)
        g.addWidget(label("<b>" + tr("Date de départ") + "</b>"), 2, 1)
        self.nom = QLineEdit(root.name if root else "")
        self.depart = QDateEdit(QDate.currentDate())
        self.depart.setCalendarPopup(True)
        self.depart.setDisplayFormat("dd/MM/yyyy")
        g.addWidget(self.nom, 3, 0)
        g.addWidget(self.depart, 3, 1)
        g.addWidget(label("<b>" + tr("Jours de forfait par mois") + "</b>"), 4, 0)
        g.addWidget(label("<b>" + tr("Heures par jour") + "</b>"), 4, 1)
        self.jours = jours_combo(0)
        self.heures = spin(1, 24, 7)
        g.addWidget(self.jours, 5, 0)
        g.addWidget(self.heures, 5, 1)
        self.info = label("", "info", wrap=True)
        g.addWidget(self.info, 6, 0, 1, 2)
        g.addWidget(label(tr("Arrêt auto après inactivité (min)")), 7, 0)
        self.inact = spin(1, 600, 30)
        g.addWidget(self.inact, 7, 1)
        self.hooks = QCheckBox(tr("Installer les hooks Claude Code"))
        self.hooks.setChecked(True)
        g.addWidget(self.hooks, 8, 0, 1, 2)
        g.addWidget(label(
            "<b>" + tr("Sera créé dans le repo") + "</b><br><tt>.timekeeper/config.json · "
            ".timekeeper/timelog.jsonl<br>timesheets/ · " + tr("2 lignes dans .gitignore")
            + "<br>.claude/settings.json (hooks)</tt>",
            "box", wrap=True), 9, 0, 1, 2)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(tr("Annuler"), slot=self.reject))
        ok = button(tr("Configurer"), "primary", self.submit)
        ok.setDefault(True)
        row.addWidget(ok)
        g.addLayout(row, 10, 0, 1, 2)
        for sig in (self.jours.currentIndexChanged, self.heures.valueChanged, self.depart.dateChanged):
            sig.connect(self.update_info)
        self.update_info()
        self.resize(520, 0)

    def choose(self):
        d = QFileDialog.getExistingDirectory(self, tr("Choisir le repo"), str(Path.home()))
        if d:
            self.path.setText(tilde(Path(d)))
            self.nom.setText(Path(d).name)

    def update_info(self):
        self.info.setText(forfait_info(self.jours.currentData(), self.heures.value(),
                                       self.depart.date().toPython()))

    def submit(self):
        root = Path(self.path.text().strip()).expanduser()
        if not self.path.text().strip() or not root.is_dir():
            QMessageBox.warning(self, tr("Configurer un repo"), tr("Choisissez un dossier existant."))
            return
        nom = self.nom.text().strip()
        if not nom:
            QMessageBox.warning(self, tr("Configurer un repo"), tr("Le nom du dossier est obligatoire."))
            return
        repo = Repo(root)
        repo.ignore_path.unlink(missing_ok=True)
        if not repo.configured:
            repo.init(store.new_config(nom, self.depart.date().toPython().isoformat(),
                                       store.parse_jours(self.jours.currentData()),
                                       self.heures.value(), self.inact.value()))
            if self.hooks.isChecked():
                try:
                    hooks.install_hooks(root)
                except ValueError:
                    QMessageBox.warning(self, "Hooks", tr(".claude/settings.json illisible : hooks non installés (fichier laissé intact)."))
        self.root = root
        self.accept()


# --- Paramètres -------------------------------------------------------------

class SettingsPage(QWidget):
    def __init__(self, win: "Window"):
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(20, 16, 20, 16)
        head = QHBoxLayout()
        head.addWidget(label(tr("Paramètres"), "title"))
        head.addStretch()
        mono_lb = label(".timekeeper/config.json", "muted")
        mono_lb.setFont(mono(11))
        head.addWidget(mono_lb)
        lay.addLayout(head)

        lay.addWidget(label(tr("DOSSIER"), "caption"))
        lay.addWidget(label("<b>" + tr("Nom du dossier") + "</b>"))
        self.nom = QLineEdit()
        lay.addWidget(self.nom)
        lay.addWidget(label("<b>" + tr("Date de départ") + "</b>"))
        self.depart = QDateEdit()
        self.depart.setCalendarPopup(True)
        self.depart.setDisplayFormat("dd/MM/yyyy")
        lay.addWidget(self.depart)

        lay.addWidget(label(tr("FORFAIT MENSUEL"), "caption"))
        g = QGridLayout()
        g.addWidget(label("<b>" + tr("Jours par mois (par quarts)") + "</b>"), 0, 0)
        g.addWidget(label("<b>" + tr("Heures par jour (entier)") + "</b>"), 0, 1)
        self.jours = jours_combo(0)
        self.heures = spin(1, 24)
        g.addWidget(self.jours, 1, 0)
        g.addWidget(self.heures, 1, 1)
        lay.addLayout(g)
        self.info = label("", "muted", wrap=True)
        lay.addWidget(self.info)
        self.jours.currentIndexChanged.connect(self.update_info)
        self.heures.valueChanged.connect(self.update_info)

        lay.addWidget(label("CLAUDE CODE", "caption"))
        row = QHBoxLayout()
        self.hooks_lb = label()
        self.hooks_btn = button("", slot=self.toggle_hooks)
        row.addWidget(self.hooks_lb)
        row.addStretch()
        row.addWidget(self.hooks_btn)
        lay.addLayout(row)
        self.battement = QCheckBox(tr("Battement de cœur (arrêt auto)"))
        lay.addWidget(self.battement)
        row = QHBoxLayout()
        row.addWidget(label(tr("Arrêt auto après inactivité (min)")))
        row.addStretch()
        self.inact = spin(1, 600)
        row.addWidget(self.inact)
        lay.addLayout(row)

        lay.addWidget(label(tr("LANGUE"), "caption"))
        row = QHBoxLayout()
        row.addWidget(label(tr("Langue de l'appli, de la CLI et des exports")))
        row.addStretch()
        self.lang = QComboBox()
        self.lang.addItem("Français", "fr")
        self.lang.addItem("English", "en")
        self.lang.setCurrentIndex(0 if i18n.lang() == "fr" else 1)
        self.lang.currentIndexChanged.connect(lambda: self.win.app.set_language(self.lang.currentData()))
        row.addWidget(self.lang)
        lay.addLayout(row)
        lay.addWidget(label(tr("S'applique tout de suite, pour tout ce Mac."), "muted", wrap=True))

        lay.addWidget(label(tr("SUIVI"), "caption"))
        lay.addWidget(button(tr("Ne plus suivre ce repo"), "danger", self.ignore))
        lay.addWidget(label(tr("Crée un fichier .timekeeper-ignore à la racine du repo. Réversible à tout moment."),
                            "muted", wrap=True))
        lay.addStretch()
        scroll.setWidget(body)
        outer.addWidget(scroll)

        foot = QHBoxLayout()
        foot.setContentsMargins(20, 10, 20, 14)
        foot.addStretch()
        foot.addWidget(button(tr("Annuler"), slot=lambda: self.win.show_page("main")))
        save = button(tr("Enregistrer"), "primary", self.save)
        foot.addWidget(save)
        outer.addLayout(foot)

    def load(self):
        cfg, t = self.win.repo.config(), store.now()
        p = E.period_for(cfg, t.year, t.month) or {"jours": 0, "heures_par_jour": 7}
        self.nom.setText(cfg["nom"])
        self.depart.setDate(QDate.fromString(cfg["date_depart"], "yyyy-MM-dd"))
        self.jours.setCurrentIndex(JOURS_CHOIX.index(float(p["jours"])))
        self.heures.setValue(p["heures_par_jour"])
        self.inact.setValue(cfg["inactivite_min"])
        self.battement.setChecked(cfg.get("battement_actif", True))
        self.update_info()
        self.update_hooks()

    def update_info(self):
        total = int(self.jours.currentData() * self.heures.value() * 60)
        self.info.setText(
            (tr("Soit {total} par mois, alerte à {alert} (80 %). Premier mois au prorata des jours ouvrés. ",
                total=E.fmt_hm(total), alert=E.fmt_hm(total * 80 // 100)) if total else "")
            + tr("0 jour : pas de forfait, le suivi du temps continue. Un changement s'applique à partir du mois en cours."))

    def update_hooks(self):
        on = hooks.hooks_installed(self.win.repo.root)
        self.hooks_lb.setText(tr("Hooks installés dans ce repo") if on else tr("Hooks non installés"))
        self.hooks_btn.setText(tr("Désinstaller") if on else tr("Installer"))

    def toggle_hooks(self):
        root = self.win.repo.root
        try:
            hooks.uninstall_hooks(root) if hooks.hooks_installed(root) else hooks.install_hooks(root)
        except ValueError:
            QMessageBox.warning(self, "Hooks", tr(".claude/settings.json illisible : rien n'a été modifié."))
        self.update_hooks()

    def ignore(self):
        self.win.repo.ignore_path.touch()
        self.win.show_current()

    def save(self):
        nom = self.nom.text().strip()
        if not nom:
            QMessageBox.warning(self, tr("Paramètres"), tr("Le nom du dossier est obligatoire."))
            return
        repo, t = self.win.repo, store.now()
        cfg = repo.config()
        cfg.update(nom=nom, date_depart=self.depart.date().toPython().isoformat(),
                   inactivite_min=self.inact.value(), battement_actif=self.battement.isChecked())
        jours, heures = store.parse_jours(self.jours.currentData()), self.heures.value()
        cur = E.period_for(cfg, t.year, t.month) or {"jours": 0, "heures_par_jour": 7}
        if (float(jours), heures) != (float(cur["jours"]), cur["heures_par_jour"]):
            store.set_forfait(cfg, f"{t:%Y-%m}", jours, heures)   # nouvelle période, passé intact
        repo.save_config(cfg)
        self.win.show_page("main")


# --- Fenêtre d'un repo ------------------------------------------------------

class Window(QMainWindow):
    def __init__(self, app: "App", root: Path):
        super().__init__()
        self.app, self.repo = app, Repo(root)
        self.key = "fenetres/" + str(root).replace("/", "|")
        self.cfg: dict | None = None
        self.st: E.State | None = None
        self.sig = None
        self.ticks = 0
        self.minimal = False
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.pages = {"main": self.build_main(), "mini": self.build_mini(),
                      "settings": SettingsPage(self), "blocked": self.build_blocked()}
        for w in self.pages.values():
            self.stack.addWidget(w)
        self.resize(WIDTH, 600)
        geom = app.settings.value(self.key + "/" + GEOM)
        if geom:
            self.restoreGeometry(geom)
        self.minimal = app.settings.value(self.key + "/plie", False, type=bool)
        self.folded = False
        self.timer = QTimer(self, interval=1000, timeout=self.tick)
        self.timer.start()
        self.show_current()

    # Construction -----------------------------------------------------------

    def build_main(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(10)

        head = QHBoxLayout()   # état à gauche, icônes à droite
        self.pill = label()
        head.addWidget(self.pill)
        head.addStretch()
        fold = QToolButton(text="⌃", toolTip=tr("Mode minimal"), clicked=lambda: self.set_minimal(True))
        self.upd_btn = QToolButton(text="⬆", toolTip=tr("Mettre à jour..."), clicked=self.app.about_and_check)
        gear = QToolButton(text="⚙", toolTip=tr("Paramètres"), clicked=lambda: self.show_page("settings"))
        gear.setStyleSheet("font-size: 24px;")   # le glyphe ⚙ est petit à taille égale
        for b in (fold, self.upd_btn, gear):
            b.setFixedSize(34, 34)
            head.addWidget(b)
        lay.addLayout(head)
        self.title = label("", "title")
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)   # très long : raccourci
        lay.addWidget(self.title)
        self.subtitle = label("", "muted")   # toute la largeur, sous le titre et les icônes
        self.subtitle.setFont(mono(11))
        self.subtitle.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)   # n'élargit pas la fenêtre
        lay.addWidget(self.subtitle)

        c, cl = card()
        cl.addWidget(label(tr("JOB EN COURS"), "caption"), alignment=Qt.AlignHCenter)
        self.job_lb = label("", wrap=True)
        self.job_lb.setAlignment(Qt.AlignHCenter)
        self.job_lb.setStyleSheet("font-size: 15px; font-weight: 600;")
        cl.addWidget(self.job_lb)
        self.big = label("00:00:00")
        self.big.setFont(mono(36))
        cl.addWidget(self.big, alignment=Qt.AlignHCenter)
        lay.addWidget(c)

        row = QHBoxLayout()
        self.primary = button("", slot=self.on_primary)
        self.stop_btn = button("■  STOP", slot=self.on_stop)
        row.addWidget(self.primary)
        row.addWidget(self.stop_btn)
        row.addWidget(button("+  NEW JOB", slot=self.on_new_job))
        lay.addLayout(row)

        row = QHBoxLayout()
        self.counters = {}
        for key in ("today", "month", "all"):
            c, cl = card()
            cap = label("", "muted")
            val = label("0h00")
            val.setFont(mono(18, bold=True))
            tok = label("", "muted")
            tok.setStyleSheet("font-size: 11px;")
            tok.setToolTip(tr("Tokens Claude Code : entrée / sortie"))
            cl.addWidget(cap)
            cl.addWidget(val)
            cl.addWidget(tok)
            self.counters[key] = (cap, val, tok)
            row.addWidget(c)
        lay.addLayout(row)

        self.forfait = QWidget()
        fl = QVBoxLayout(self.forfait)
        fl.setContentsMargins(0, 4, 0, 0)
        r = QHBoxLayout()
        self.f_title = label()
        self.f_nums = label()
        self.f_nums.setFont(mono(12))
        r.addWidget(self.f_title)
        r.addStretch()
        r.addWidget(self.f_nums)
        fl.addLayout(r)
        self.gauge = Gauge()
        fl.addWidget(self.gauge)
        self.f_info = label("", "muted")
        fl.addWidget(self.f_info)
        self.banner = label("", "banner", wrap=True)
        fl.addWidget(self.banner)
        lay.addWidget(self.forfait)

        lay.addWidget(label("<b>" + tr("Libellé du job en cours") + "</b>"))
        self.comment = QLineEdit()
        self.comment.setPlaceholderText(tr("Ex. : maquette validée avec le client (Entrée pour ajouter)"))
        self.comment.returnPressed.connect(self.on_comment)
        lay.addWidget(self.comment)

        self.update_lb = label("", "info", wrap=True)
        self.update_lb.linkActivated.connect(lambda _: self.app.about())
        self.update_lb.hide()
        lay.addWidget(self.update_lb)
        self.notice = QFrame(objectName="notice")   # message à lire puis fermer
        nl = QHBoxLayout(self.notice)
        nl.setContentsMargins(10, 8, 8, 8)
        self.notice_lb = label("", wrap=True)
        nl.addWidget(self.notice_lb, 1)
        self.notice_close = QToolButton(text="✕", objectName="close", toolTip=tr("Fermer"),
                                        clicked=lambda: (self.notice.hide(), self.fit()))
        self.notice_close.setFixedSize(26, 26)
        nl.addWidget(self.notice_close, alignment=Qt.AlignTop)
        self.notice.hide()
        lay.addWidget(self.notice)
        lay.addStretch()

        foot = QHBoxLayout()
        self.hooks_lb = label("", "muted")
        foot.addWidget(self.hooks_lb)
        foot.addStretch()
        foot.addWidget(button("⤓  EXPORT", "dark", self.on_export))
        lay.addLayout(foot)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(w)
        return scroll

    def build_mini(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(12, 6, 8, 6)
        self.m_dot = label("●")
        self.m_job = label()
        self.m_job.setStyleSheet("font-weight: 600;")
        self.m_job.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.m_time = label("00:00:00")
        self.m_time.setFont(mono(16))
        self.m_btn = button("", slot=self.on_primary)
        self.m_btn.setFixedWidth(44)
        unfold = button("⌄", slot=lambda: self.set_minimal(False))
        unfold.setFixedWidth(40)
        lay.addWidget(self.m_dot)
        lay.addWidget(self.m_job, 1)
        lay.addWidget(self.m_time)
        lay.addWidget(self.m_btn)
        lay.addWidget(unfold)
        return w

    def build_blocked(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 40, 24, 24)
        self.b_title = label("", "title")
        self.b_text = label("", "muted", wrap=True)
        lay.addWidget(self.b_title)
        lay.addWidget(self.b_text)
        row = QHBoxLayout()
        row.addStretch()
        self.b_ignore = button(tr("Ne jamais suivre ce repo"), slot=self.on_never)
        self.b_go = button("", "primary", self.on_blocked_go)
        row.addWidget(self.b_ignore)
        row.addWidget(self.b_go)
        lay.addLayout(row)
        self.b_note = label(tr("« Ne jamais suivre » crée .timekeeper-ignore à la racine : la question ne sera plus posée, sur aucun Mac."),
                            "muted", wrap=True)
        lay.addWidget(self.b_note)
        lay.addStretch()
        return w

    # Pages ------------------------------------------------------------------

    def show_page(self, name: str):
        if name == "settings":
            self.pages["settings"].load()
        if name == "main" and self.minimal:
            name = "mini"
        self.stack.setCurrentWidget(self.pages[name])
        self.apply_size(name == "mini")
        self.refresh(force=True)
        self.fit()

    def show_current(self):
        """Choisit la page selon l'état du repo : écarté, non configuré ou suivi."""
        r = self.repo
        self.setWindowTitle(f"Time Keeper · {r.root.name}")
        if r.ignored or not r.configured:
            self.b_title.setText(tr("Ce repo est écarté") if r.ignored else tr("Ce repo n'est pas suivi"))
            self.b_text.setText(
                f"{tilde(r.root)} " + (tr("contient .timekeeper-ignore : le time keeper l'ignore.")
                                       if r.ignored else
                                       tr("n'a pas encore de time keeper. Voulez-vous le configurer ?")))
            self.b_go.setText(tr("Réactiver le suivi") if r.ignored else tr("Configurer"))
            self.b_ignore.setVisible(not r.ignored)
            self.b_note.setVisible(not r.ignored)
            self.stack.setCurrentWidget(self.pages["blocked"])
            self.apply_size(False)
            self.fit()
            return
        self.sig = None
        self.show_page("main")
        QTimer.singleShot(0, self.settle)   # contrôle de cohérence à l'ouverture

    def apply_size(self, mini: bool):
        """Plie (barre fine) ou déplie (hauteur ajustée au contenu par fit)."""
        if mini == self.folded:
            return
        if mini:
            self.setFixedHeight(52)
            self.setMinimumWidth(340)
        self.folded = mini
        self.fit()

    def main_height(self) -> int:
        """Hauteur du contenu de la page principale (dans sa zone de défilement), à cette largeur."""
        c = self.pages["main"].widget()
        return c.heightForWidth(self.width()) if c.hasHeightForWidth() else c.sizeHint().height()

    def fit(self):
        """Page principale : hauteur = contenu, sans espace vide (seule la largeur se règle).
        Autres pages : hauteur libre."""
        if self.folded:
            return
        if self.stack.currentWidget() is self.pages["main"]:
            h = self.main_height()
            if (self.minimumHeight(), self.maximumHeight()) != (h, h):
                self.setFixedHeight(h)
        elif self.maximumHeight() != QWIDGETSIZE_MAX:
            self.setMinimumHeight(300)
            self.setMaximumHeight(QWIDGETSIZE_MAX)
            self.resize(self.width(), 620)

    def set_minimal(self, on: bool):
        self.minimal = on
        self.app.settings.setValue(self.key + "/plie", on)
        self.show_page("main")

    # Lecture ------------------------------------------------------------------

    def signature(self):
        out = []
        for p in (self.repo.log_path, self.repo.config_path):
            try:
                s = p.stat()
                out.append((s.st_mtime_ns, s.st_size))
            except FileNotFoundError:
                out.append(None)
        return out

    def reload(self):
        try:
            self.cfg = self.repo.config()
            events, bad = self.repo.read()
        except (OSError, ValueError) as e:
            self.show_notice(tr("Lecture impossible : {e}", e=e))
            return
        self.st = E.replay(events)
        if bad:
            self.show_notice(tr("Ligne(s) {n} de timelog.jsonl illisible(s), ignorée(s).",
                                n=", ".join(map(str, bad))))
        self.sig = self.signature()

    def tick(self):
        if self.stack.currentWidget() is self.pages["blocked"]:
            if self.repo.configured and not self.repo.ignored:
                self.show_current()
            return
        if not self.repo.configured or self.repo.ignored:
            self.show_current()
            return
        self.ticks += 1
        if self.ticks % 15 == 0:
            self.maintain()
        self.refresh()

    def maintain(self):
        """Arrêt auto et alertes (même contrôle que les hooks et la CLI)."""
        try:
            with self.repo.locked(blocking=False):
                st, msgs = hooks.maintain(self.repo, self.repo.config(),
                                          E.replay(self.repo.read()[0]), store.now())
        except (BlockingIOError, OSError, ValueError):
            return
        for m in msgs:
            self.show_notice(m)

    def show_notice(self, text: str):
        """Message à lire puis fermer (✕)."""
        self.notice_lb.setText(text)
        self.notice.show()
        self.fit()

    # Affichage ------------------------------------------------------------------

    def refresh(self, force=False):
        if force or self.signature() != self.sig:
            self.reload()
        if not self.st or not self.cfg:
            return
        st, cfg, t = self.st, self.cfg, store.now()
        seg_secs = (t - st.current.start).total_seconds() if st.current else 0
        timer = E.fmt_hms(seg_secs)

        # Mode minimal
        bg, fg = PILLS[st.status]
        text = pill_text(st.status)
        self.m_dot.setStyleSheet(f"color: {fg}; font-size: 14px;")
        self.m_job.setText(self.m_job.fontMetrics().elidedText(
            st.job or tr("Aucun job"), Qt.ElideRight, max(self.m_job.width(), 60)))
        self.m_time.setText(timer)
        self.m_btn.setText("❚❚" if st.status == E.EN_COURS else "▶")
        restyle(self.m_btn, "amber" if st.status == E.EN_COURS else "primary")
        if self.stack.currentWidget() is not self.pages["main"]:
            return
        upd = self.app.update
        self.update_lb.setVisible(bool(upd and upd.newer))
        if upd and upd.newer:
            self.update_lb.setText(f"⬆ {upd.message()} <a href='#'>" + tr("Mettre à jour…") + "</a>")

        self.title.setToolTip(cfg["nom"])
        self.title.setText(self.title.fontMetrics().elidedText(cfg["nom"], Qt.ElideRight, self.title.width()))
        today = E.fr_date(t.date())
        full = f"{tilde(self.repo.root)} · " + (today.lower() if i18n.lang() == "fr" else today)
        self.subtitle.setToolTip(full)   # chemin trop long : raccourci au milieu
        self.subtitle.setText(self.subtitle.fontMetrics().elidedText(full, Qt.ElideMiddle, self.width() - 40))
        self.pill.setText(text)
        self.pill.setStyleSheet(f"background: {bg}; color: {fg}; border-radius: 11px; "
                                "padding: 3px 10px; font-weight: 600;")
        self.job_lb.setText(st.job or tr("Aucun job : NEW JOB ou START pour en choisir un"))
        self.big.setText(timer)
        self.primary.setText({E.EN_COURS: "❚❚  PAUSE", E.PAUSE: tr("▶  REPRENDRE"),
                              E.ARRETE: "▶  START"}[st.status])
        restyle(self.primary, "amber" if st.status == E.EN_COURS else "primary")
        self.stop_btn.setEnabled(st.status != E.ARRETE)
        self.comment.setEnabled(bool(st.job))

        lines = E.day_lines(st.segments, t)
        tot = E.totals(lines, t.date())
        depart = date.fromisoformat(cfg["date_depart"])
        for key, cap, val in (("today", tr("Aujourd'hui"), tot.today), ("month", tr("Ce mois"), tot.month),
                              ("all", tr("Depuis le {d}", d=f"{depart:%d/%m}"), tot.all)):
            self.counters[key][0].setText(cap)
            self.counters[key][1].setText(E.fmt_hm(val))
        tok = E.token_totals(st.tokens, t.date())
        for key, (_, _, lb) in self.counters.items():
            lb.setVisible(tok["all"] != [0, 0])   # rien tant que Claude Code n'a pas servi
            lb.setText(f"{E.fmt_tokens(tok[key][0])} / {E.fmt_tokens(tok[key][1])}")

        plan = E.planned_minutes(cfg, t.year, t.month)
        self.forfait.setVisible(bool(plan))
        if plan:
            p = E.period_for(cfg, t.year, t.month)
            pct = E.percent(tot.month, plan)
            self.f_title.setText("<b>" + tr("Forfait {month} · {d} j × {h} h", month=E.month_name(t.month),
                                            d=fmt_jours(p["jours"]), h=p["heures_par_jour"]) + "</b>")
            self.f_nums.setText(tr("{done} / {plan} · {pct} %", done=E.fmt_hm(tot.month),
                                   plan=E.fmt_hm(plan), pct=pct))
            self.gauge.ratio = tot.month / plan
            self.gauge.update()
            self.f_info.setText(tr("Alerte à 80 % ({alert}). Écart actuel : {gap}",
                                   alert=E.fmt_hm(plan * 80 // 100), gap=E.fmt_ecart(tot.month - plan)))
            over = tot.month * 100 >= plan * 80
            self.banner.setVisible(over)
            if over:
                self.banner.setText(
                    tr("⚠ Forfait de {month} à {pct} % : ", month=E.month_name(t.month), pct=pct)
                    + (tr("reste {t}.", t=E.fmt_hm(plan - tot.month)) if tot.month < plan
                       else tr("dépassement de {t}.", t=E.fmt_hm(tot.month - plan))))

        if hooks.hooks_installed(self.repo.root):
            hb = self.repo.heartbeat()
            ago = ""
            if hb:
                mins = int((t - hb).total_seconds() // 60)
                ago = (tr(" · activité à l'instant") if mins < 1 else tr(" · activité il y a {n} min", n=mins)
                       if mins < 60 else tr(" · dernière activité {t}", t=f"{hb:%d/%m %H:%M}"))
            self.hooks_lb.setText(tr("∿ Hooks actifs{ago}", ago=ago))
        else:
            self.hooks_lb.setText(tr("Hooks non installés"))
        self.fit()   # une ligne de job ou le forfait en plus : la fenêtre suit

    # Actions ------------------------------------------------------------------

    def write(self, *events) -> bool:
        """Écrit des événements sous verrou ; état relu juste avant (CLI et hooks écrivent aussi)."""
        try:
            with self.repo.locked(blocking=False):
                for e in events:
                    ts = e.pop("_ts", None)
                    self.repo.append(e, ts=ts)
        except BlockingIOError:
            self.show_notice(tr("Journal occupé (une commande tk attend une réponse). Réessayez."))
            return False
        self.notice.hide()
        self.refresh(force=True)
        return True

    def fresh(self) -> E.State:
        self.refresh(force=True)
        return self.st

    def settle(self) -> bool:
        """Timer resté ouvert depuis un jour précédent sans battement : je choisis l'heure de fin."""
        st, t = self.fresh(), store.now()
        if not st or not hooks.open_overnight(self.repo, self.cfg, st, t):
            return True
        seg, last = st.current, hooks.last_activity(self.repo, st)
        where = tr(" sur {host}", host=st.last_host) if st.last_host and st.last_host != store.host() else ""
        d = QDialog(self)
        d.setWindowTitle(tr("Timer resté ouvert"))
        lay = QVBoxLayout(d)
        lay.addWidget(label(tr("Le timer est resté ouvert{where} depuis le {start}", where=where,
                               start=f"{seg.start:%d/%m %H:%M}") + f"<br><b>{seg.job}</b><br><br>"
                            + tr("Heure de fin à retenir (par défaut : dernière activité connue) :"), wrap=True))
        dte = QDateTimeEdit(from_dt(last))
        dte.setDisplayFormat("dd/MM/yyyy HH:mm")
        dte.setMinimumDateTime(from_dt(seg.start))
        dte.setMaximumDateTime(from_dt(t))
        lay.addWidget(dte)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(tr("Plus tard"), slot=d.reject))
        row.addWidget(button(tr("Clôturer"), "primary", d.accept))
        lay.addLayout(row)
        if d.exec() != QDialog.Accepted:
            return False
        return self.write({"event": "STOP", "_ts": max(to_dt(dte.dateTime()), seg.start)})

    def ask_job(self, subtitle: str) -> str | None:
        d = NewJobDialog(self, self.st.jobs if self.st else [], subtitle)
        return d.job() if d.exec() == QDialog.Accepted and d.job() else None

    def on_primary(self):
        st = self.fresh()
        if st.status == E.EN_COURS:
            if self.settle():
                self.write({"event": "PAUSE"})
        elif st.status == E.PAUSE:
            self.write({"event": "RESUME"})
        else:
            job = st.job or self.ask_job(tr("Aucun job pour l'instant : le décompte démarrera sur celui-ci."))
            if job:
                self.write({"event": "START", "job": job})

    def on_stop(self):
        if self.fresh().status != E.ARRETE and self.settle() and self.st.status != E.ARRETE:
            self.write({"event": "STOP"})

    def on_new_job(self):
        if not self.settle():
            return
        st = self.st
        sub = (tr("Le segment en cours sera clôturé et le décompte repartira sur ce job.")
               if st.status != E.ARRETE else tr("Le timer est arrêté : START lancera le décompte sur ce job."))
        job = self.ask_job(sub)
        if job:
            self.write({"event": "NEW_JOB", "job": job})

    def on_comment(self):
        text = self.comment.text().strip()
        st = self.fresh()
        if text and st.job and self.write({"event": "COMMENT", "job": st.job, "text": text}):
            self.comment.clear()

    def on_export(self):
        t = store.now()
        path, days, done = write_month(self.repo.root, self.cfg, self.fresh(), t.year, t.month, t)
        self.show_notice(tr("✓ timesheets/{f} mis à jour ({n} {days}, {dur})", f=f"{path.stem}.md + .xlsx", n=days,
                            days=tr("jours") if days > 1 else tr("jour"), dur=E.fmt_hm(done)))

    def on_never(self):
        self.repo.ignore_path.touch()
        self.show_current()

    def on_blocked_go(self):
        if self.repo.ignored:
            self.repo.ignore_path.unlink(missing_ok=True)
            self.show_current()
        else:
            d = ConfigureDialog(self, self.repo.root)
            if d.exec() == QDialog.Accepted:
                self.show_current()

    def export_on_close(self):
        """Export du mois en cours à la fermeture ; ne bloque jamais la fermeture."""
        if not self.st or self.repo.ignored or not self.repo.configured:
            return
        try:
            t = store.now()
            write_month(self.repo.root, self.repo.config(), self.fresh(), t.year, t.month, t)
        except Exception:
            pass

    def closeEvent(self, ev):
        self.app.settings.setValue(self.key + "/" + GEOM, self.saveGeometry())
        if self.app.windows.get(self.repo.root) is self:   # pas une reconstruction (changement de langue)
            self.export_on_close()
            self.app.windows.pop(self.repo.root)
        super().closeEvent(ev)


# --- Aide, À propos, mises à jour ------------------------------------------------

class UpdateCheck(QThread):
    """git ls-remote dans un fil séparé : la fenêtre ne se fige jamais."""
    done = Signal(object)

    def run(self):
        self.done.emit(version.check())


class UpdateInstall(QThread):
    """pipx reinstall dans un fil séparé (peut prendre une minute)."""
    done = Signal(object)

    def run(self):
        self.done.emit(version.install_update())


class HelpDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(tr("Aide de Time Keeper"))
        lay = QVBoxLayout(self)
        view = QTextBrowser()
        view.setOpenExternalLinks(True)
        view.setMarkdown(version.help_text())
        view.setStyleSheet("background: white; border: none; padding: 12px;")
        lay.addWidget(view)
        self.resize(680, 760)


class AboutDialog(QDialog):
    def __init__(self, app: "App"):
        super().__init__()
        self.app = app
        self.setWindowTitle(tr("À propos de Time Keeper"))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.addWidget(label("Time Keeper", "title"))
        lay.addWidget(label(f"Version {version.describe()}", "muted"))
        lay.addWidget(label(tr("Suivi du temps par dossier client : CLI tk, hooks Claude Code et application macOS."),
                            wrap=True))
        link = label(f'<a href="{version.REPO_PAGE}">{version.REPO_PAGE}</a>')
        link.setOpenExternalLinks(True)
        lay.addWidget(link)
        author = label('© Philippe Buschini (<a href="https://www.buschini.com">www.buschini.com</a>)', "muted")
        author.setOpenExternalLinks(True)
        lay.addWidget(author)
        lay.addWidget(label(tr("Distribué sous licence MIT."), "muted"))
        self.status = label("", "muted", wrap=True)
        lay.addWidget(self.status)
        row = QHBoxLayout()
        self.update_btn = button(tr("Mettre à jour"), slot=self.on_update_btn)
        self.mode = "check"
        row.addWidget(self.update_btn)
        row.addStretch()
        close = button(tr("Fermer"), "primary", self.accept)
        close.setDefault(True)
        row.addWidget(close)
        lay.addLayout(row)
        if app.update:
            self.set_status(app.update)
        self.setMinimumWidth(460)
        self.adjustSize()

    def on_update_btn(self):
        """Un seul bouton, trois étapes voulues : vérifier, puis installer, puis relancer."""
        if self.mode == "install":
            self.update_btn.setEnabled(False)
            self.status.setText(tr("Installation en cours… (jusqu'à une minute)"))
            self.installer = UpdateInstall()
            self.installer.done.connect(self.installed)
            self.installer.start()
        elif self.mode == "relaunch":
            self.app.relaunch()
        else:
            self.check()

    def check(self):
        self.status.setText(tr("Vérification en cours…"))
        self.app.check_updates()

    def set_status(self, c: version.Check):
        self.status.setText(c.message())
        self.mode = "install" if c.newer else "check"
        self.update_btn.setText(tr("Installer la mise à jour") if c.newer else tr("Mettre à jour"))

    def installed(self, err: str | None):
        self.update_btn.setEnabled(True)
        if err:
            self.status.setText(err)
            return
        self.app.update = None
        self.status.setText(tr("✓ Mise à jour installée."))
        self.mode = "relaunch"
        self.update_btn.setText(tr("Relancer Time Keeper"))


class WelcomeWindow(QWidget):
    """Premier lancement (aucun repo récent) : choisir quoi ouvrir, sans sélecteur imposé."""

    def __init__(self, app: "App"):
        super().__init__()
        self.setWindowTitle("Time Keeper")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 22)
        lay.addWidget(label(tr("Bienvenue dans Time Keeper"), "title"))
        lay.addWidget(label(tr("Choisissez le repo client à suivre. L'application rouvrira ensuite automatiquement le dernier repo utilisé."),
                            "muted", wrap=True))
        recents = app.recents()
        if recents:
            lay.addWidget(label(tr("REPOS RÉCENTS"), "caption"))
            for p in recents[:5]:
                lay.addWidget(button(tilde(Path(p)), slot=lambda _=False, p=p: app.open(Path(p))))
        row = QHBoxLayout()
        row.addWidget(button(tr("Configurer un repo..."), slot=lambda: app.configure()))
        row.addStretch()
        row.addWidget(button(tr("Ouvrir un repo..."), "primary", app.ask_open))
        lay.addLayout(row)
        self.setMinimumWidth(460)


# --- Application ------------------------------------------------------------

class App:
    def __init__(self):
        # Propre à chaque Mac ; nom d'organisation fixé par main() (les tests en mettent un autre).
        self.settings = QSettings(QApplication.organizationName() or "timekeeper", "Time Keeper")
        self.windows: dict[Path, Window] = {}
        self.welcome_win: WelcomeWindow | None = None
        self.menubar = QMenuBar()   # sans parent : barre de menus globale macOS
        self.update: version.Check | None = None
        self.checker: UpdateCheck | None = None
        self.about_dlg: AboutDialog | None = None
        self.help_dlg: HelpDialog | None = None
        self.build_menus()
        # Quitter (⌘Q, menu, relance) : export des fenêtres encore ouvertes.
        QApplication.instance().aboutToQuit.connect(
            lambda: [w.export_on_close() for w in list(self.windows.values())])

    def build_menus(self):
        self.menubar.clear()
        m = self.menubar.addMenu(tr("Fichier"))
        self.action(m, tr("Configurer un repo..."), "Ctrl+N", lambda: self.configure())
        self.action(m, tr("Ouvrir un repo..."), "Ctrl+O", self.ask_open)
        self.recent_menu = m.addMenu(tr("Repos récents"))
        self.recent_menu.aboutToShow.connect(self.fill_recents)
        m.addSeparator()
        self.action(m, tr("Réactiver le suivi d'un repo..."), None, self.reactivate)
        lm = self.menubar.addMenu("Langue / Language")
        for code, name in (("fr", "Français"), ("en", "English")):
            a = QAction(name, self.menubar, checkable=True, checked=i18n.lang() == code)
            a.triggered.connect(lambda _=False, c=code: self.set_language(c))
            lm.addAction(a)
        h = self.menubar.addMenu(tr("Aide"))
        about = QAction(tr("À propos de Time Keeper"), self.menubar)
        about.setMenuRole(QAction.AboutRole)   # macOS le place dans le menu « Time Keeper »
        about.triggered.connect(self.about)
        h.addAction(about)
        self.action(h, tr("Aide de Time Keeper"), QKeySequence.HelpContents, self.help)
        self.action(h, tr("Mettre à jour..."), None, self.about_and_check)

    def set_language(self, code: str):
        """Change la langue (enregistrée pour ce Mac) et reconstruit menus et fenêtres."""
        if code == i18n.lang():
            return
        i18n.set_lang(code)
        self.build_menus()
        for dlg in (self.help_dlg, self.about_dlg):
            if dlg:
                dlg.close()
        self.help_dlg = self.about_dlg = None
        # Nouvelle fenêtre ouverte avant de fermer l'ancienne : l'appli ne quitte jamais entre les deux.
        for root, old in reversed(list(self.windows.items())):
            self.settings.setValue(old.key + "/" + GEOM, old.saveGeometry())
            del self.windows[root]
            self.open(root)
            old.close()
        if self.welcome_win:
            old, self.welcome_win = self.welcome_win, WelcomeWindow(self)
            self.welcome_win.show()
            old.close()

    def help(self):
        self.help_dlg = self.help_dlg or HelpDialog()
        self.help_dlg.show()
        self.help_dlg.raise_()

    def about(self):
        self.about_dlg = self.about_dlg or AboutDialog(self)
        self.about_dlg.show()
        self.about_dlg.raise_()

    def about_and_check(self):
        self.about()
        self.about_dlg.check()

    def check_updates(self):
        if self.checker and self.checker.isRunning():
            return
        self.checker = UpdateCheck()
        self.checker.done.connect(self.on_update)
        self.checker.start()

    def on_update(self, c: version.Check):
        self.settings.setValue("maj/derniere", time.time())
        self.update = c
        if self.about_dlg:
            self.about_dlg.set_status(c)

    def relaunch(self):
        """Nouvelle instance (nouvelle version) sur les mêmes repos, puis fin de celle-ci."""
        import subprocess
        subprocess.Popen([sys.executable, "-m", "timekeeper.gui", *map(str, self.windows)],
                         start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        QApplication.quit()

    def start_update_checks(self):
        """Au démarrage, puis une fois par jour (contrôlé toutes les heures)."""
        self.check_updates()
        self.daily = QTimer(interval=3600 * 1000, timeout=self.maybe_check)
        self.daily.start()

    def maybe_check(self):
        if time.time() - float(self.settings.value("maj/derniere", 0)) >= 86400:
            self.check_updates()

    def action(self, menu, text, shortcut, slot):
        a = QAction(text, self.menubar)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.triggered.connect(slot)
        menu.addAction(a)

    def recents(self) -> list[str]:
        return [p for p in (self.settings.value("recents", []) or []) if Path(p).is_dir()]

    def fill_recents(self):
        self.recent_menu.clear()
        for p in self.recents():
            name = Path(p).name
            try:
                name = Repo(Path(p)).config()["nom"]
            except (OSError, ValueError, KeyError):
                pass
            self.action(self.recent_menu, f"{name}  {tilde(Path(p))}", None,
                        lambda _=False, p=p: self.open(Path(p)))
        if not self.recent_menu.actions():
            self.recent_menu.addAction(tr("Aucun")).setEnabled(False)

    def open(self, path: Path) -> Window:
        root = store.find_root(path.expanduser().resolve())
        w = self.windows.get(root)
        if not w:
            w = self.windows[root] = Window(self, root)
        w.show()
        w.raise_()
        w.activateWindow()
        if self.welcome_win:
            self.welcome_win.close()
            self.welcome_win = None
        recents = [str(root)] + [p for p in self.recents() if p != str(root)]
        self.settings.setValue("recents", recents[:10])
        return w

    def start(self, argv: list[str]) -> None:
        """Repos passés en argument (tk gui), sinon le dernier repo utilisé, sinon l'accueil."""
        for a in argv:
            self.open(Path(a))
        if not self.windows:
            recents = self.recents()
            if recents:
                self.open(Path(recents[0]))
            else:
                self.welcome_win = WelcomeWindow(self)
                self.welcome_win.show()

    def pick(self, title: str) -> Path | None:
        start = (self.recents() or [str(Path.home())])[0]
        d = QFileDialog.getExistingDirectory(None, title, str(Path(start).parent))
        return Path(d) if d else None

    def ask_open(self) -> bool:
        p = self.pick(tr("Ouvrir un repo"))
        if p:
            self.open(p)
        return bool(p)

    def configure(self, root: Path | None = None):
        d = ConfigureDialog(None, root)
        if d.exec() == QDialog.Accepted and d.root:
            w = self.open(d.root)
            w.show_current()

    def reactivate(self):
        p = self.pick(tr("Réactiver le suivi d'un repo"))
        if p:
            Repo(store.find_root(p.resolve())).ignore_path.unlink(missing_ok=True)
            self.open(p).show_current()


def mac_app_name(name: str) -> None:
    """Menu de l'appli « Time Keeper » et non « Python ».

    L'exécutable est le Python de pipx (son bundle Python.app) : macOS prend le nom du menu dans
    l'Info.plist de ce bundle. On le remplace en mémoire avant que Qt ne crée le menu.
    """
    import ctypes
    import ctypes.util
    try:
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        ctypes.cdll.LoadLibrary(ctypes.util.find_library("Foundation"))
    except (OSError, TypeError):
        return
    objc.objc_getClass.restype = objc.sel_registerName.restype = ctypes.c_void_p
    objc.objc_getClass.argtypes = objc.sel_registerName.argtypes = [ctypes.c_char_p]
    ptr = ctypes.c_void_p
    addr = ctypes.cast(objc.objc_msgSend, ptr).value
    send0 = ctypes.CFUNCTYPE(ptr, ptr, ptr)(addr)
    send_str = ctypes.CFUNCTYPE(ptr, ptr, ptr, ctypes.c_char_p)(addr)
    send2 = ctypes.CFUNCTYPE(None, ptr, ptr, ptr, ptr)(addr)
    sel, cls = objc.sel_registerName, objc.objc_getClass
    nsstr = lambda s: send_str(cls(b"NSString"), sel(b"stringWithUTF8String:"), s.encode())
    bundle = send0(cls(b"NSBundle"), sel(b"mainBundle"))
    for which in (b"infoDictionary", b"localizedInfoDictionary"):
        info = send0(bundle, sel(which))
        if info:
            send2(info, sel(b"setObject:forKey:"), nsstr(name), nsstr("CFBundleName"))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if sys.platform == "darwin":
        mac_app_name("Time Keeper")
    qapp = QApplication(sys.argv[:1])
    qapp.setApplicationName("Time Keeper")
    qapp.setOrganizationName("timekeeper")
    qapp.setWindowIcon(QIcon(str(Path(__file__).with_name("icon.png"))))   # icône du Dock
    qapp.setStyleSheet(QSS)
    qapp.setFont(QFontDatabase.systemFont(QFontDatabase.GeneralFont))
    app = App()
    app.start_update_checks()
    app.start(argv)
    return qapp.exec()


if __name__ == "__main__":
    sys.exit(main())
