"""Test de fumée de l'appli (Qt hors écran). Ignoré si PySide6 n'est pas installé."""
import json
import os
from datetime import datetime

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from timekeeper import cli, gui, hooks, store  # noqa: E402


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(store, "now", lambda: datetime.fromisoformat("2026-11-26T09:00:00+01:00"))
    monkeypatch.setattr(hooks, "notify", lambda *a: None)
    qapp = QApplication.instance() or QApplication([])
    qapp.setOrganizationName("timekeeper-tests")   # QSettings isolés des vrais
    a = gui.App()
    a.settings.clear()
    yield a
    for w in list(a.windows.values()):
        w.close()


def events(root):
    return [json.loads(l)["event"] for l in (root / ".timekeeper/timelog.jsonl").read_text().splitlines()]


def test_fenetre_principale_et_actions(app, tmp_path, monkeypatch):
    cli.main(["init", "--nom", "ACME", "--depart", "2026-11-16", "--jours", "7,5"])
    w = app.open(tmp_path)
    assert w.title.text() == "ACME" and w.primary.text().endswith("START")
    monkeypatch.setattr(gui.Window, "ask_job", lambda self, sub: "Veille : création workflow")
    w.on_primary()                                   # START (job demandé)
    assert w.primary.text().endswith("PAUSE")
    w.comment.setText("Maquette validée")
    w.on_comment()
    w.on_primary(); w.on_primary()                   # pause puis reprise
    monkeypatch.setattr(gui.Window, "ask_job", lambda self, sub: "Référentiel : analyse")
    w.on_new_job()
    w.on_stop()
    assert events(tmp_path) == ["START", "COMMENT", "PAUSE", "RESUME", "NEW_JOB", "STOP"]
    assert not list((tmp_path / "timesheets").glob("*"))   # STOP n'exporte pas
    assert w.forfait.isVisibleTo(w) and "27h30" in w.f_nums.text()
    w.on_export()
    assert (tmp_path / "timesheets/2026-11.md").exists()
    assert w.notice.isVisibleTo(w)
    w.notice_close.click()                             # ✕ : le message se ferme
    assert not w.notice.isVisibleTo(w)
    w.refresh()                                      # (l'appli actualise chaque seconde)
    fit = w.main_height()
    assert w.height() == fit and fit < 700           # hauteur = contenu, sans espace vide
    w.set_minimal(True)
    assert w.stack.currentWidget() is w.pages["mini"] and w.height() == 52
    w.set_minimal(False)
    assert w.height() == fit                         # reprend la hauteur du contenu
    w.show_page("settings")
    assert w.height() > fit - 100 and w.maximumHeight() > 10000   # paramètres : hauteur libre
    w.show_page("main")
    assert w.height() == fit


def test_relit_les_changements_de_la_cli(app, tmp_path):
    cli.main(["init", "--jours", "0"])
    w = app.open(tmp_path)
    assert not w.forfait.isVisibleTo(w)              # sans forfait : zone masquée
    cli.main(["start", "A : b"])
    w.tick()
    assert w.pill.text() == "● En cours"


def test_repo_non_configure_puis_ignore(app, tmp_path):
    w = app.open(tmp_path)
    assert w.stack.currentWidget() is w.pages["blocked"]
    w.on_never()
    assert (tmp_path / ".timekeeper-ignore").exists() and "écarté" in w.b_title.text()
    w.on_blocked_go()                                # réactiver
    assert not (tmp_path / ".timekeeper-ignore").exists()


def test_configurer_un_repo(app, tmp_path):
    d = gui.ConfigureDialog(None, tmp_path)
    d.nom.setText("Client X")
    d.jours.setCurrentIndex(gui.JOURS_CHOIX.index(7.5))
    assert "52h30 par mois" in d.info.text()
    d.submit()
    assert d.result() == QDialog.Accepted
    cfg = json.loads((tmp_path / ".timekeeper/config.json").read_text())
    assert cfg["nom"] == "Client X" and cfg["forfaits"][0]["jours"] == 7.5
    assert hooks.hooks_installed(tmp_path)


def test_parametres_ajoutent_une_periode(app, tmp_path):
    cli.main(["init", "--nom", "ACME", "--depart", "2026-09-01", "--jours", "7,5"])
    w = app.open(tmp_path)
    w.show_page("settings")
    s = w.pages["settings"]
    s.jours.setCurrentIndex(gui.JOURS_CHOIX.index(10))
    s.save()
    cfg = json.loads((tmp_path / ".timekeeper/config.json").read_text())
    assert [(p["depuis"], p["jours"]) for p in cfg["forfaits"]] == [("2026-09", 7.5), ("2026-11", 10)]


def test_aide_a_propos_et_bandeau_de_mise_a_jour(app, tmp_path, monkeypatch):
    from timekeeper import version
    cli.main(["init", "--jours", "0"])
    w = app.open(tmp_path)
    monkeypatch.setattr(version, "check", lambda: version.Check("0.2.0", "a" * 40, "a" * 40))
    w.upd_btn.click()                                # icône ⬆ : fenêtre de mise à jour, vérification lancée
    assert app.about_dlg.isVisible() and app.about_dlg.status.text() == "Vérification en cours…"
    app.checker.wait()
    QApplication.processEvents()
    assert app.about_dlg.status.text() == "Time Keeper est à jour."
    app.help()
    assert "Aide de Time Keeper" in app.help_dlg.findChild(gui.QTextBrowser).toPlainText()
    app.about()
    app.on_update(version.Check("0.2.0", "a" * 40, "b" * 40))
    assert "Nouvelle version disponible (bbbbbbb)" in app.about_dlg.status.text()
    w.refresh()
    assert w.update_lb.isVisibleTo(w) and "Mettre à jour" in w.update_lb.text()
    assert app.about_dlg.update_btn.text() == "Installer la mise à jour"
    monkeypatch.setattr(version, "install_update", lambda: None)
    app.about_dlg.on_update_btn()                    # installation (fil séparé)
    app.about_dlg.installer.wait()
    QApplication.processEvents()
    assert app.about_dlg.update_btn.text() == "Relancer Time Keeper"
    app.on_update(version.Check("0.2.0", "a" * 40, "a" * 40))
    w.refresh()
    assert not w.update_lb.isVisibleTo(w)
    app.help_dlg.close(); app.about_dlg.close()


def test_lancement_sans_repo(app, tmp_path):
    app.start([])                                    # aucun récent : accueil, pas de sélecteur
    assert app.welcome_win and app.welcome_win.isVisible() and not app.windows
    cli.main(["init", "--jours", "0"])
    app.open(tmp_path)                               # ouvrir un repo ferme l'accueil
    assert app.welcome_win is None
    for w in list(app.windows.values()):
        w.close()
    app.start([])                                    # relance : rouvre le dernier repo utilisé
    assert list(app.windows) == [tmp_path.resolve()]


def test_commutateur_de_langue(app, tmp_path, monkeypatch):
    from timekeeper import i18n
    monkeypatch.setattr(i18n, "PREFS", tmp_path / "prefs.json")
    cli.main(["init", "--nom", "ACME", "--depart", "2026-11-16", "--jours", "7,5"])
    w = app.open(tmp_path)
    assert w.primary.text().endswith("START") and "Aujourd'hui" in w.counters["today"][0].text()
    try:
        app.set_language("en")
        w2 = app.windows[tmp_path.resolve()]
        assert w2 is not w and "Today" in w2.counters["today"][0].text()
        assert app.menubar.actions()[0].text() == "File"
        assert json.loads((tmp_path / "prefs.json").read_text()) == {"lang": "en"}
    finally:
        app.set_language("fr")
    assert "Aujourd'hui" in app.windows[tmp_path.resolve()].counters["today"][0].text()


def test_tokens_sous_les_compteurs(app, tmp_path):
    cli.main(["init", "--jours", "0"])
    w = app.open(tmp_path)
    assert not w.counters["today"][2].isVisibleTo(w)        # sans tokens : rien d'affiché
    with open(tmp_path / ".timekeeper/timelog.jsonl", "a") as f:
        f.write(json.dumps({"ts": "2026-11-26T08:00:00+01:00", "event": "TOKENS", "session": "s",
                            "day": "2026-11-26", "job": "A", "in": 1_234_567, "out": 4_200,
                            "upto": "2026-11-26T08:00:00+01:00"}) + "\n")
    w.refresh(force=True)
    assert w.counters["today"][2].isVisibleTo(w)
    assert [w.counters[k][2].text() for k in ("today", "month", "all")] == ["1,2 M / 4 k"] * 3


def test_langue_dans_les_parametres(app, tmp_path, monkeypatch):
    cli.main(["init", "--jours", "0"])
    w = app.open(tmp_path)
    w.show_page("settings")
    page = w.pages["settings"]
    assert page.lang.currentData() == "fr"
    called = []
    monkeypatch.setattr(app, "set_language", called.append)
    page.lang.setCurrentIndex(1)
    assert called == ["en"]


def test_export_a_la_fermeture_et_en_quittant(app, tmp_path):
    cli.main(["init", "--jours", "0"])
    md = tmp_path / "timesheets/2026-11.md"
    w = app.open(tmp_path)
    w.close()
    assert md.exists()                                     # fenêtre fermée : export
    md.unlink()
    app.open(tmp_path)
    QApplication.instance().aboutToQuit.emit()             # ⌘Q / Quitter
    assert md.exists()
    md.unlink()
    try:
        app.set_language("en")                             # reconstruction : pas d'export
        assert not md.exists()
    finally:
        app.set_language("fr")
