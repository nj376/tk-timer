import subprocess

import pytest

from timekeeper import cli, version


def fake_git(remote=None, fail=None):
    def run(cmd, **kw):
        if fail == "timeout":
            raise subprocess.TimeoutExpired(cmd, 10)
        if fail:
            return subprocess.CompletedProcess(cmd, 128, "", f"fatal: {fail}\n")
        return subprocess.CompletedProcess(cmd, 0, f"{remote}\trefs/heads/main\n" if remote else "", "")
    return run


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setattr(version, "installed", lambda: ("0.2.0", "a" * 40, version.REPO_URL))


def test_a_jour(local, monkeypatch):
    monkeypatch.setattr(subprocess, "run", fake_git("a" * 40))
    c = version.check()
    assert not c.newer and c.message() == "Time Keeper est à jour."


def test_nouvelle_version(local, monkeypatch):
    monkeypatch.setattr(subprocess, "run", fake_git("b" * 40))
    c = version.check()
    assert c.newer and c.message() == "Nouvelle version disponible (bbbbbbb)."


@pytest.mark.parametrize("fail,msg", [("timeout", "GitHub ne répond pas"),
                                      ("Could not read from remote repository.", "Could not read")])
def test_echec_sans_blocage(local, monkeypatch, fail, msg):
    monkeypatch.setattr(subprocess, "run", fake_git(fail=fail))
    c = version.check()
    assert not c.newer and msg in c.message()


def test_ls_remote_non_interactif(local, monkeypatch):
    seen = {}

    def run(cmd, **kw):
        seen.update(kw)
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(subprocess, "run", run)
    version.check()
    assert "BatchMode=yes" in seen["env"]["GIT_SSH_COMMAND"] and seen["timeout"]
    assert seen["stdin"] == subprocess.DEVNULL


def test_tk_version_et_aide(local, monkeypatch, capsys):
    monkeypatch.setattr(subprocess, "run", fake_git("b" * 40))
    assert cli.main(["version"]) == 0
    out = capsys.readouterr().out
    assert "Time Keeper 0.2.0" in out and "tk update" in out
    monkeypatch.setattr(subprocess, "run", fake_git(fail="timeout"))
    assert cli.main(["version"]) == 1
    capsys.readouterr()
    assert cli.main(["aide"]) == 0
    assert capsys.readouterr().out.startswith("# Aide de Time Keeper")


@pytest.fixture
def pipx(local, monkeypatch, tmp_path):
    """Installation pipx simulée : enregistre les commandes lancées."""
    calls = []
    monkeypatch.setattr(version, "from_pipx", lambda: True)
    monkeypatch.setattr(version, "pipx_exe", lambda: "/opt/homebrew/bin/pipx")
    monkeypatch.setattr(version, "APP", tmp_path / "absent.app")
    return calls


def runner(calls, remote="b" * 40, pipx_code=0):
    def run(cmd, **kw):
        calls.append(cmd)
        if cmd[0] == "git":
            return subprocess.CompletedProcess(cmd, 0, f"{remote}\trefs/heads/main\n", "")
        return subprocess.CompletedProcess(cmd, pipx_code, "", "" if not pipx_code else "error: ssh refusé\n")
    return run


def test_update_a_jour_n_installe_rien(pipx, monkeypatch, capsys):
    monkeypatch.setattr(subprocess, "run", runner(pipx, remote="a" * 40))
    assert cli.main(["update"]) == 0
    assert "à jour" in capsys.readouterr().out
    assert [c[0] for c in pipx] == ["git"]


def test_update_installe_la_nouvelle_version(pipx, monkeypatch, capsys):
    monkeypatch.setattr(subprocess, "run", runner(pipx))
    assert cli.main(["update"]) == 0
    assert pipx[-1] == ["/opt/homebrew/bin/pipx", "reinstall", "timekeeper"]
    assert "Mise à jour installée" in capsys.readouterr().out


def test_update_trouve_pipx_et_uv_hors_terminal(pipx, monkeypatch):
    """Appli lancée depuis le Finder : PATH réduit, mais pipx et uv doivent être trouvés."""
    seen = {}

    def run(cmd, **kw):
        seen.update(kw)
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setenv("PATH", "/usr/bin:/bin:/usr/sbin:/sbin")
    monkeypatch.setattr(subprocess, "run", run)
    assert version.install_update() is None
    path = seen["env"]["PATH"].split(":")
    assert path[:4] == ["/usr/bin", "/bin", "/usr/sbin", "/sbin"]
    assert "/opt/homebrew/bin" in path and str(version.Path.home() / ".local/bin") in path


def test_update_echec_pipx(pipx, monkeypatch, capsys):
    monkeypatch.setattr(subprocess, "run", runner(pipx, pipx_code=1))
    assert cli.main(["update"]) == 1
    err = capsys.readouterr().err
    assert "ssh refusé" in err and "pipx install --force" in err


def test_update_installation_de_developpement(local, monkeypatch):
    monkeypatch.setattr(version, "from_pipx", lambda: False)
    assert "git pull" in version.install_update()


def test_pipx_installe_par_pip_user_trouve_hors_terminal(tmp_path, monkeypatch):
    import importlib
    (tmp_path / "Library/Python/3.13/bin").mkdir(parents=True)
    monkeypatch.setattr(version.Path, "home", lambda: tmp_path)
    try:
        monkeypatch.setenv("PATH", "/usr/bin:/bin")
        assert str(tmp_path / "Library/Python/3.13/bin") in importlib.reload(version).tool_path()
    finally:
        monkeypatch.undo()
        importlib.reload(version)
