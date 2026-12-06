import json
from datetime import datetime

import pytest

from timekeeper import cli, store


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """Repo configuré, horloge pilotable via clock[0]."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()
    clock = [datetime.fromisoformat("2026-11-26T09:00:00+01:00")]
    monkeypatch.setattr(store, "now", lambda: clock[0])
    assert cli.main(["init", "--nom", "ACME", "--depart", "2026-11-16", "--jours", "7,5"]) == 0
    return tmp_path, clock


def tk(*args):
    return cli.main(list(args))


def events(root):
    return [json.loads(l) for l in (root / ".timekeeper/timelog.jsonl").read_text().splitlines()]


def at(clock, hhmm, day="26"):
    clock[0] = datetime.fromisoformat(f"2026-11-{day}T{hhmm}:00+01:00")


def test_init_cree_fichiers_et_gitignore_sans_doublon(repo):
    root, _ = repo
    cfg = json.loads((root / ".timekeeper/config.json").read_text())
    assert cfg["forfaits"] == [{"depuis": "2026-11", "jours": 7.5, "heures_par_jour": 7}]
    assert (root / "timesheets").is_dir()
    assert tk("init") == 1   # déjà configuré
    (root / ".timekeeper/config.json").unlink()
    assert tk("init") == 0
    assert (root / ".gitignore").read_text().count(".timekeeper/heartbeat") == 1


def test_init_valeur_invalide_code_2(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert tk("init", "--jours", "7,3") == 2
    assert "quarts" in capsys.readouterr().err
    assert not (tmp_path / ".timekeeper").exists()


def test_journee_complete_et_status(repo, capsys):
    root, clock = repo
    assert tk("start") == 2                       # aucun job, hors terminal
    assert tk("start", "Veille:création  workflow") == 0
    at(clock, "09:40"); assert tk("comment", "Maquette validée") == 0
    at(clock, "10:00"); assert tk("new-job", "Référentiel : analyse") == 0
    at(clock, "12:30"); assert tk("pause") == 0
    at(clock, "13:30"); assert tk("pause") == 0    # reprise
    at(clock, "14:00"); assert tk("new-job", "Veille : création workflow") == 0
    at(clock, "15:00"); assert tk("stop") == 0
    assert [e["event"] for e in events(root)] == [
        "START", "COMMENT", "NEW_JOB", "PAUSE", "RESUME", "NEW_JOB", "STOP"]
    assert events(root)[0]["job"] == "Veille : création workflow"
    assert all("host" in e for e in events(root))
    capsys.readouterr()
    assert tk("status") == 0
    out = capsys.readouterr().out
    assert "Aujourd'hui   5h00" in out
    assert "Ce mois       5h00 / 27h30 (18 %)  alerte à 22h00" in out
    assert "○ arrêté" in out


def test_timer_reste_ouvert_hors_terminal(repo, capsys):
    root, clock = repo
    tk("start", "A : b")
    at(clock, "08:00", day="27")
    assert tk("pause") == 2                        # refuse de compter la nuit
    assert "tk stop --at HH:MM" in capsys.readouterr().err
    assert tk("status") == 0                       # simple avertissement
    assert tk("stop", "--at", "08:30") == 2        # 08:30 le 26 < début 09:00 -> 27 08:30 > maintenant
    assert tk("stop", "--at", "18:00") == 0
    assert events(root)[-1]["ts"] == "2026-11-26T18:00:00+01:00"


def test_log_et_edit(repo, capsys):
    root, clock = repo
    tk("start", "A : b"); at(clock, "10:00"); tk("stop")
    at(clock, "11:00"); tk("start"); at(clock, "12:00"); tk("stop")
    assert tk("edit", "09:00", "--end", "09:30") == 0
    assert tk("edit", "11:00", "--delete") == 0
    assert tk("edit", "--add", "--start", "14:00", "--end", "15:15", "--job", "C : d") == 0
    assert tk("edit", "07:00", "--delete") == 2   # aucun segment
    assert tk("edit", "--add", "--start", "14:00") == 2
    capsys.readouterr()
    assert tk("log") == 0
    out = capsys.readouterr().out
    assert "Jeudi 26 novembre 2026" in out and "Total 1h45" in out
    assert "11:00" not in out


def test_config_ajoute_une_periode(repo, capsys):
    root, _ = repo
    assert tk("config", "--jours", "10", "--depuis", "2027-01") == 0
    assert tk("config", "--heures", "7.5") == 2
    cfg = json.loads((root / ".timekeeper/config.json").read_text())
    assert [p["depuis"] for p in cfg["forfaits"]] == ["2026-11", "2027-01"]


def test_ignore_et_repo_non_configure(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert tk("status") == 1
    assert tk("ignore") == 0 and (tmp_path / ".timekeeper-ignore").exists()
    assert tk("start", "A") == 1
    assert tk("init") == 1
    assert tk("unignore") == 0 and not (tmp_path / ".timekeeper-ignore").exists()


def test_ligne_illisible_signalee_sans_bloquer(repo, capsys):
    root, clock = repo
    tk("start", "A : b")
    with open(root / ".timekeeper/timelog.jsonl", "a") as f:
        f.write("{pas du json")           # ligne tronquée, sans fin de ligne
    at(clock, "10:00")
    assert tk("stop") == 0
    assert "Ligne 2" in capsys.readouterr().err
    lines = (root / ".timekeeper/timelog.jsonl").read_text().splitlines()
    assert json.loads(lines[-1])["event"] == "STOP"


def test_edit_avertit_des_chevauchements(repo, capsys):
    root, clock = repo
    tk("start", "A : b"); at(clock, "10:00"); tk("stop")
    at(clock, "11:00"); tk("start"); at(clock, "12:00"); tk("stop")
    capsys.readouterr()
    assert tk("edit", "--add", "--start", "09:30", "--end", "09:45", "--job", "C") == 0
    assert "Chevauche 26/11 09:00 → 10:00" in capsys.readouterr().out
    assert tk("edit", "09:00", "--end", "10:30") == 0          # pas de faux positif sur lui-même
    assert "Chevauche 26/11 09:00" not in capsys.readouterr().out
    assert tk("edit", "--add", "--start", "10:30", "--end", "11:00", "--job", "C") == 0  # bord à bord
    assert "Chevauche" not in capsys.readouterr().out
    assert events(root)[-1]["action"] == "add"               # enregistré malgré l'avertissement


def test_export_ecrit_le_fichier_du_mois(repo, capsys):
    root, clock = repo
    tk("start", "A : b"); at(clock, "10:30"); tk("stop")
    capsys.readouterr()
    assert tk("export") == 0
    assert "timesheets/2026-11.md + .xlsx mis à jour (1 jour, 1h30)" in capsys.readouterr().out
    md = (root / "timesheets/2026-11.md").read_text()
    assert "### Jeudi 26 novembre 2026 | Total jour 1h30" in md
    assert tk("export", "2026-13") == 2
    assert tk("export", "2026-10") == 0 and (root / "timesheets/2026-10.md").exists()


def test_install_app(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "gui_available", lambda: True)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    old = tmp_path / "home/Applications/Time Keeper.app"
    old.mkdir(parents=True)
    dest = tmp_path / "Applications"
    dest.mkdir()
    assert cli.main(["install-app", "--dest", str(dest)]) == 0
    exe = dest / "Time Keeper.app/Contents/MacOS/timekeeper"
    assert exe.exists() and "-m timekeeper.gui" in exe.read_text()
    assert (dest / "Time Keeper.app/Contents/Resources/icon.icns").stat().st_size > 1000
    plist = (dest / "Time Keeper.app/Contents/Info.plist").read_text()
    assert "CFBundleIconFile" in plist
    # Jamais sous Rosetta : sinon git et pipx, lancés par l'appli, échouent (outils Apple arm64).
    assert "LSRequiresNativeExecution" in plist and "hw.optional.arm64" in exe.read_text()
    assert "-x86_64" not in exe.read_text()          # inconnu du arch d'un Mac Intel
    import plistlib
    assert plistlib.loads(plist.encode())["LSArchitecturePriority"] == ["arm64", "x86_64"]
    assert not old.exists()                                    # pas de doublon
