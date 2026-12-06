import io
import json
import os
import subprocess
import sys
from datetime import datetime

import pytest

from timekeeper import cli, hooks, store


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """Repo configuré, horloge pilotable, notifications capturées."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()
    clock = [datetime.fromisoformat("2026-11-26T09:00:00+01:00")]
    monkeypatch.setattr(store, "now", lambda: clock[0])
    notes = []
    monkeypatch.setattr(hooks, "notify", lambda title, text: notes.append(title))
    monkeypatch.setattr(hooks, "SESSIONS", tmp_path / "cache-sessions")   # hors des vrais caches
    assert cli.main(["init", "--nom", "ACME", "--depart", "2026-11-16", "--jours", "7,5"]) == 0
    return tmp_path, clock, notes


def at(clock, hhmm, day="26"):
    clock[0] = datetime.fromisoformat(f"2026-11-{day}T{hhmm}:00+01:00")


def hook(monkeypatch, root, name, **payload):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"cwd": str(root), **payload})))
    return cli.main(["hook", name])


def events(root):
    return [json.loads(l) for l in (root / ".timekeeper/timelog.jsonl").read_text().splitlines()]


# --- Silence et code 0 ---

@pytest.mark.parametrize("setup", ["non_configure", "ignore", "config_cassee", "stdin_invalide"])
def test_hook_silencieux_code_0(tmp_path, setup):
    (tmp_path / ".git").mkdir()
    if setup == "ignore":
        (tmp_path / ".timekeeper-ignore").touch()
    if setup == "config_cassee":
        (tmp_path / ".timekeeper").mkdir()
        (tmp_path / ".timekeeper/config.json").write_text("{cassé")
    stdin = "pas du json" if setup == "stdin_invalide" else json.dumps({"cwd": str(tmp_path)})
    for name in ("session-start", "activity", "session-end", "inconnu"):
        r = subprocess.run([sys.executable, "-m", "timekeeper.cli", "hook", name], input=stdin,
                           capture_output=True, text=True, cwd=tmp_path)
        assert (r.returncode, r.stdout, r.stderr) == (0, "", "")


def test_hook_silencieux_sur_un_repo_configure(repo, monkeypatch, capsys):
    root, clock, _ = repo
    cli.main(["start", "A : b"])
    capsys.readouterr()
    assert hook(monkeypatch, root, "activity") == 0
    assert capsys.readouterr() == ("", "")


def test_hook_verrou_pris_ne_bloque_pas(repo, monkeypatch):
    root, clock, _ = repo
    cli.main(["start", "A : b"])
    with store.Repo(root).locked():
        assert hook(monkeypatch, root, "activity") == 0   # rend la main aussitôt
    assert not (root / ".timekeeper/heartbeat").exists()


# --- Battement et AUTO_STOP ---

def test_auto_stop_a_la_derniere_activite(repo, monkeypatch):
    root, clock, notes = repo
    cli.main(["start", "A : b"])
    at(clock, "09:10"); hook(monkeypatch, root, "activity")
    at(clock, "09:20"); hook(monkeypatch, root, "activity")
    at(clock, "09:45"); hook(monkeypatch, root, "activity")     # 25 min : rien
    assert events(root)[-1]["event"] == "START"
    at(clock, "10:20"); hook(monkeypatch, root, "activity")     # 35 min : arrêt à 09:45
    assert events(root)[-1] == {**events(root)[-1], "event": "AUTO_STOP",
                                "ts": "2026-11-26T09:45:00+01:00"}
    assert notes == ["Timer arrêté à 9h45"]
    hook(monkeypatch, root, "activity")
    assert notes == ["Timer arrêté à 9h45"]                     # pas de répétition


def test_non_arme_hors_claude_code(repo, capsys):
    root, clock, _ = repo
    cli.main(["start", "A : b"])
    at(clock, "17:00")
    cli.main(["status"])
    assert events(root)[-1]["event"] == "START"                 # 8 h sans battement : rien


def test_battement_desactive(repo, monkeypatch):
    root, clock, _ = repo
    cli.main(["config", "--battement", "off"])
    cli.main(["start", "A : b"])
    at(clock, "09:10"); hook(monkeypatch, root, "activity")
    assert not (root / ".timekeeper/heartbeat").exists()
    at(clock, "12:00"); cli.main(["status"])
    assert events(root)[-1]["event"] == "START"


def test_pas_de_battement_en_pause(repo, monkeypatch):
    root, clock, _ = repo
    cli.main(["start", "A : b"]); cli.main(["pause"])
    hook(monkeypatch, root, "activity")
    assert not (root / ".timekeeper/heartbeat").exists()


def test_nuit_de_travail_armee_comptee_sans_question(repo, monkeypatch):
    root, clock, _ = repo
    at(clock, "20:00"); cli.main(["start", "A : b"])
    for hhmm, day in [("20:20", "26"), ("20:45", "26"), ("21:10", "26"), ("21:30", "26"),
                      ("21:55", "26"), ("22:20", "26"), ("22:45", "26"), ("23:10", "26"),
                      ("23:35", "26"), ("23:55", "26"), ("00:15", "27"), ("00:40", "27")]:
        at(clock, hhmm, day); hook(monkeypatch, root, "activity")
    at(clock, "00:50", "27")
    assert cli.main(["new-job", "C : d"]) == 0                  # pas de refus : battement armé


def test_timer_oublie_la_veille_non_arme_par_le_hook(repo, monkeypatch, capsys):
    root, clock, notes = repo
    cli.main(["start", "A : b"])                                # lancé à la main, jamais armé
    at(clock, "08:00", "27")
    hook(monkeypatch, root, "activity")
    assert not (root / ".timekeeper/heartbeat").exists()       # la nuit n'est pas validée
    hook(monkeypatch, root, "session-start", source="startup")
    assert notes == ["Timer resté ouvert · ACME"]
    hook(monkeypatch, root, "session-end", reason="logout")
    assert events(root)[-1]["event"] == "START"                 # pas de STOP qui compterait la nuit


# --- SessionStart / SessionEnd ---

def test_session_start_notifie_si_arrete(repo, monkeypatch):
    root, _, notes = repo
    hook(monkeypatch, root, "session-start", source="clear")
    hook(monkeypatch, root, "session-start", source="compact")
    assert notes == []
    hook(monkeypatch, root, "session-start", source="startup")
    assert notes == ["Time keeper arrêté · ACME"]


def test_session_end_stop_sauf_clear(repo, monkeypatch):
    root, clock, _ = repo
    cli.main(["start", "A : b"])
    at(clock, "10:00"); hook(monkeypatch, root, "session-end", reason="clear")
    assert events(root)[-1]["event"] == "START"
    hook(monkeypatch, root, "session-end", reason="prompt_input_exit")
    assert events(root)[-1]["event"] == "STOP"


# --- Alertes de forfait ---

def small_forfait():
    # 0,25 j × 1 h = 15 min/mois ; novembre au prorata 11/21 -> 8 min ; 80 % = 6,4 min.
    cli.main(["config", "--jours", "0,25", "--heures", "1", "--depuis", "2026-11"])


def test_alertes_80_puis_100_une_seule_fois(repo, monkeypatch, capsys):
    root, clock, notes = repo
    small_forfait()
    cli.main(["start", "A : b"])
    at(clock, "09:07"); cli.main(["status"])
    assert notes == ["Forfait ACME à 80 %"]
    assert "⚠ Forfait ACME à 80 % : 0h07 sur 0h08 en novembre. Reste 0h01." in capsys.readouterr().out
    at(clock, "09:07"); hook(monkeypatch, root, "activity")
    assert notes == ["Forfait ACME à 80 %"]
    at(clock, "09:09"); hook(monkeypatch, root, "activity")
    assert notes == ["Forfait ACME à 80 %", "Forfait ACME à 100 %"]
    assert [e["level"] for e in events(root) if e["event"] == "ALERT"] == [80, 100]


def test_alertes_franchies_d_un_coup(repo, capsys):
    root, clock, notes = repo
    small_forfait()
    cli.main(["edit", "--add", "--start", "08:00", "--end", "08:30", "--job", "A"])
    cli.main(["status"])
    assert [e["level"] for e in events(root) if e["event"] == "ALERT"] == [80, 100]
    assert notes == ["Forfait ACME à 100 %"]
    assert "Écart +0h22" in capsys.readouterr().out


def test_sans_forfait_aucune_alerte(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    notes = []
    monkeypatch.setattr(hooks, "notify", lambda t, x: notes.append(t))
    cli.main(["init", "--jours", "0"])
    cli.main(["edit", "--add", "--start", "08:00", "--end", "18:00", "--job", "A"])
    cli.main(["status"])
    assert notes == []


# --- Installation ---

def test_install_et_uninstall_preservent_les_autres_hooks(repo):
    root, _, _ = repo
    other = {"type": "command", "command": "echo autre"}
    (root / ".claude").mkdir()
    (root / ".claude/settings.json").write_text(json.dumps(
        {"model": "opus", "hooks": {"PostToolUse": [{"matcher": "Edit", "hooks": [other]}]}}))
    assert cli.main(["install-hooks"]) == 0
    assert cli.main(["install-hooks"]) == 0                      # idempotent
    data = json.loads((root / ".claude/settings.json").read_text())
    assert set(data["hooks"]) == {"SessionStart", "UserPromptSubmit", "PostToolUse", "SessionEnd"}
    assert sum("tk hook" in h["command"] for g in data["hooks"]["PostToolUse"] for h in g["hooks"]) == 1
    assert hooks.hooks_installed(root)
    assert cli.main(["uninstall-hooks"]) == 0
    data = json.loads((root / ".claude/settings.json").read_text())
    assert data == {"model": "opus", "hooks": {"PostToolUse": [{"matcher": "Edit", "hooks": [other]}]}}


def test_settings_illisible_jamais_ecrase(repo):
    root, _, _ = repo
    (root / ".claude").mkdir()
    (root / ".claude/settings.json").write_text("{cassé")
    assert cli.main(["install-hooks"]) == 1
    assert (root / ".claude/settings.json").read_text() == "{cassé"


def test_init_avec_hooks(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["init", "--hooks"]) == 0
    assert hooks.hooks_installed(tmp_path)


# --- Résumé de session ---

def test_resume_de_session_en_commentaire(repo, monkeypatch):
    root, clock, _ = repo
    cli.main(["start", "Veille : workflow"])
    sid = {"session_id": "abc-123"}
    for _ in range(3):
        hook(monkeypatch, root, "activity", hook_event_name="UserPromptSubmit", prompt="secret", **sid)
    for f, n in (("a.py", 3), ("src/b.py", 2), ("c.md", 1), ("d.py", 1)):
        for _ in range(n):
            hook(monkeypatch, root, "activity", hook_event_name="PostToolUse", tool_name="Edit",
                 tool_input={"file_path": str(root / f)}, **sid)
    hook(monkeypatch, root, "activity", hook_event_name="PostToolUse", tool_name="Read",
         tool_input={"file_path": str(root / "e.py")}, **sid)                   # lecture : ignorée
    hook(monkeypatch, root, "activity", hook_event_name="PostToolUse", tool_name="Write",
         tool_input={"file_path": "/etc/hors-du-repo"}, **sid)                   # hors du repo : ignoré
    at(clock, "09:20")
    hook(monkeypatch, root, "session-end", reason="prompt_input_exit", **sid)
    comment, stop = events(root)[-2:]
    assert comment["event"] == "COMMENT" and comment["job"] == "Veille : workflow"
    assert comment["text"] == ("Session Claude Code : 3 messages, "
                               "4 fichiers modifiés (a.py, src/b.py, c.md, +1)")
    assert "secret" not in json.dumps(events(root))                             # jamais le texte des messages
    assert stop["event"] == "STOP"
    assert not list((root / "cache-sessions").glob("*"))                         # fichier temporaire supprimé


def test_resume_vide_ou_sans_job(repo, monkeypatch):
    root, clock, _ = repo
    hook(monkeypatch, root, "session-end", reason="logout", session_id="vide")
    hook(monkeypatch, root, "activity", hook_event_name="UserPromptSubmit", session_id="s2")
    hook(monkeypatch, root, "session-end", reason="logout", session_id="s2")    # aucun job : rien
    assert events(root) == []


def test_session_id_assaini(repo, monkeypatch):
    root, _, _ = repo
    cli.main(["start", "A : b"])
    hook(monkeypatch, root, "activity", hook_event_name="UserPromptSubmit", session_id="../../x")
    assert [p.name for p in (root / "cache-sessions").iterdir()] == ["x.log"]


# --- Tokens Claude Code ---

def reply(mid, ts, inp, out, cache_r=0):
    u = {"input_tokens": inp, "cache_creation_input_tokens": 0, "cache_read_input_tokens": cache_r,
         "output_tokens": out}
    return json.dumps({"type": "assistant", "timestamp": ts, "uuid": mid + ts,
                       "message": {"id": mid, "usage": u}}) + "\n"


def test_tokens_par_jour_et_par_job_sous_agents_et_reprise(repo, monkeypatch, tmp_path):
    root, clock, _ = repo
    tr_ = tmp_path / "s1.jsonl"
    tr_.write_text(
        reply("m1", "2026-11-26T08:30:00Z", 10, 5, cache_r=1000)      # 09:30 locale : job A
        + reply("m1", "2026-11-26T08:30:00Z", 10, 5, cache_r=1000)    # même réponse, 2e ligne
        + '{"type": "user", "message": "pas d\'usage"}\n{cassé "usage"\n'
        + reply("m2", "2026-11-26T09:30:00Z", 20, 7))                 # 10:30 : job C
    (tmp_path / "s1/subagents").mkdir(parents=True)
    (tmp_path / "s1/subagents/a.jsonl").write_text(reply("m3", "2026-11-26T08:45:00Z", 100, 1))
    cli.main(["start", "P1 : a"]); at(clock, "10:00"); cli.main(["new-job", "c"]); at(clock, "11:00")
    payload = dict(session_id="s1", transcript_path=str(tr_))
    hook(monkeypatch, root, "session-end", **payload)
    tok = [e for e in events(root) if e["event"] == "TOKENS"]
    assert [(e["job"], e["in"], e["out"]) for e in tok] == [("P1 : a", 1110, 6), ("c", 20, 7)]
    assert events(root)[-3]["event"] == "STOP"                       # le STOP passe avant
    # Reprise de la session : seules les nouvelles réponses comptent.
    with open(tr_, "a") as f:
        f.write(reply("m4", "2026-11-27T08:00:00Z", 3, 4))
    hook(monkeypatch, root, "session-end", **payload)
    tok = [e for e in events(root) if e["event"] == "TOKENS"]
    assert [(e["day"], e["job"], e["in"]) for e in tok[2:]] == [("2026-11-27", "c", 3)]


def test_tokens_dans_export_et_status(repo, monkeypatch, tmp_path, capsys):
    root, clock, _ = repo
    tr_ = tmp_path / "s.jsonl"
    tr_.write_text(reply("m1", "2026-11-26T08:30:00Z", 2, 418_000, cache_r=1_200_000)
                   + reply("m2", "2026-11-26T09:30:00Z", 950, 30))
    cli.main(["start", "Site : a"]); at(clock, "10:00"); cli.main(["new-job", "Appel"]); at(clock, "11:00")
    hook(monkeypatch, root, "session-end", session_id="s", transcript_path=str(tr_))
    capsys.readouterr()
    assert cli.main(["status"]) == 0
    assert "Tokens        1,2 M / 418 k aujourd'hui · 1,2 M / 418 k ce mois" in capsys.readouterr().out
    assert cli.main(["export"]) == 0
    md = (root / "timesheets/2026-11.md").read_text()
    assert "*Tokens Claude Code :*\n- Général : 950 en entrée, 30 en sortie\n- Site : 1,2 M en entrée, 418 k en sortie" in md
    assert "- Tokens Claude Code du mois : 1,2 M en entrée, 418 k en sortie" in md
    assert "  - Site : 1,2 M en entrée, 418 k en sortie (depuis le début : 1,2 M en entrée, 418 k en sortie)" in md


def test_tokens_en_direct_toutes_les_5_minutes(repo, monkeypatch, tmp_path):
    root, clock, _ = repo
    tr_ = tmp_path / "live.jsonl"
    tr_.write_text(reply("m1", "2026-11-26T08:10:00Z", 10, 1))
    payload = dict(session_id="live", transcript_path=str(tr_), hook_event_name="UserPromptSubmit")
    tok = lambda: [(e["in"], e["out"]) for e in events(root) if e["event"] == "TOKENS"]
    cli.main(["start", "A : b"])
    at(clock, "09:15"); hook(monkeypatch, root, "activity", **payload)
    assert tok() == [(10, 1)]                                     # première activité : tout de suite
    with open(tr_, "a") as f:                                     # m1 sur une 2e ligne, puis m2,
        f.write(reply("m1", "2026-11-26T08:10:01Z", 10, 1) + reply("m2", "2026-11-26T08:16:00Z", 5, 2)
                + '{"type": "assistant", "message": {"id": "m3", "usa')   # et une ligne en cours
    at(clock, "09:18"); hook(monkeypatch, root, "activity", **payload)
    assert tok() == [(10, 1)]                                     # moins de 5 min : rien
    at(clock, "09:21"); hook(monkeypatch, root, "activity", **payload)
    assert tok() == [(10, 1), (5, 2)]                             # m1 pas recompté, m3 incomplet
    with open(tr_, "a") as f:
        f.write('ge": {"input_tokens": 7, "output_tokens": 3}}, "timestamp": "2026-11-26T08:22:00Z"}\n')
    at(clock, "09:23"); hook(monkeypatch, root, "session-end", **payload)
    assert tok() == [(10, 1), (5, 2), (7, 3)]                     # fin de session : le reste, sans attendre
    assert not list((tmp_path / "cache-sessions").glob("*.tok"))
