"""Version installée et contrôle des mises à jour (dernier commit de `main` sur GitHub).

Bibliothèque standard uniquement. Jamais appelé par les hooks (lent : accès réseau).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from .i18n import lang, tr

REPO_URL = "https://github.com/nj376/tk-timer.git"
REPO_PAGE = "https://nj376.github.io/tk-timer/"  # site de présentation, affiché dans « À propos »
UPDATE_CMD = "tk update"
APP = Path("/Applications/Time Keeper.app")
# Ni question ni attente infinie (installations SSH : clé protégée ou réseau absent) -> échec rapide.
GIT_ENV = {"GIT_TERMINAL_PROMPT": "0",
           "GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o ConnectTimeout=5"}


def _git(*args, cwd=None, timeout=10) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout,
                       env={**os.environ, **GIT_ENV}, stdin=subprocess.DEVNULL)
    if r.returncode:
        raise RuntimeError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else tr("erreur git"))
    return r.stdout.strip()


def installed() -> tuple[str, str | None, str]:
    """(numéro de version, commit installé ou None, URL du dépôt)."""
    try:
        dist = metadata.distribution("timekeeper")
        num = dist.version
        info = json.loads(dist.read_text("direct_url.json") or "{}")
    except (metadata.PackageNotFoundError, ValueError):
        num, info = "dev", {}
    commit = info.get("vcs_info", {}).get("commit_id")
    url = info.get("url", REPO_URL) if "vcs_info" in info else REPO_URL
    if not commit:   # installation de développement : commit du dossier source
        try:
            commit = _git("rev-parse", "HEAD", cwd=Path(__file__).parent, timeout=3)
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            commit = None
    return num, commit, url


@dataclass
class Check:
    version: str
    local: str | None
    remote: str | None = None
    error: str | None = None

    @property
    def newer(self) -> bool:
        return bool(self.local and self.remote and self.local != self.remote)

    def message(self) -> str:
        if self.error:
            return tr("Impossible de vérifier les mises à jour : {e}", e=self.error)
        if self.newer:
            return tr("Nouvelle version disponible ({c}).", c=self.remote[:7])
        return tr("Time Keeper est à jour.") if self.local else tr("Commit installé inconnu : vérification impossible.")


def check() -> Check:
    num, local, url = installed()
    c = Check(num, local)
    try:
        out = _git("ls-remote", url, "refs/heads/main")
        c.remote = out.split()[0] if out else None
        if not c.remote:
            c.error = tr("branche main introuvable")
    except subprocess.TimeoutExpired:
        c.error = tr("GitHub ne répond pas")
    except (OSError, RuntimeError) as e:
        c.error = str(e) or tr("git indisponible")
    return c


def from_pipx() -> bool:
    try:
        info = json.loads(metadata.distribution("timekeeper").read_text("direct_url.json") or "{}")
    except (metadata.PackageNotFoundError, ValueError):
        return False
    return "vcs_info" in info


# Lancée depuis le Finder, l'appli n'a que /usr/bin:/bin:/usr/sbin:/sbin dans son PATH :
# pipx et uv (moteur d'installation de pipx) sont dans l'un de ces dossiers. Le dernier couvre
# pipx installé par « pip install --user » (Mac Intel sans Homebrew, Python de python.org).
TOOL_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", str(Path.home() / ".local/bin"),
             *sorted(map(str, Path.home().glob("Library/Python/*/bin")), reverse=True))


def tool_path() -> str:
    path = os.environ.get("PATH", "").split(os.pathsep)
    return os.pathsep.join(path + [d for d in TOOL_DIRS if d not in path])


def pipx_exe() -> str | None:
    """pipx, y compris lancé depuis le Finder (PATH réduit)."""
    return shutil.which("pipx", path=tool_path())


def install_update() -> str | None:
    """Installe la dernière version (jamais appelé sans action de l'utilisateur).

    pipx reinstall, puis l'app macOS recréée si elle existe. None = réussi, sinon le message d'erreur.
    """
    # pipx reinstall remet l'ancienne version en cas d'échec (« restored ») ; le message garde
    # la commande de réinstallation pour le cas où ce ne serait pas possible.
    if not from_pipx():
        return tr("Installation de développement : mettez à jour avec git pull.")
    exe = pipx_exe()
    if not exe:
        return tr("pipx introuvable sur ce Mac.")
    try:
        r = subprocess.run([exe, "reinstall", "timekeeper"], capture_output=True, text=True, timeout=600,
                           env={**os.environ, **GIT_ENV, "PATH": tool_path()}, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        return tr("Échec de la mise à jour : {e}", e=e)
    if r.returncode:
        lines = (r.stderr.strip() or r.stdout.strip() or "pipx").splitlines()
        err = next((x for x in lines if not x.startswith(("⛔", "Alternatively", "PIPX_"))), lines[-1])
        return tr("Échec de la mise à jour : {e}", e=err) + "\n" + tr(
            "Pour réinstaller : pipx install --force 'timekeeper[gui] @ git+{url}'", url=REPO_URL)
    if APP.exists():   # le lanceur de l'app pointe vers le Python de pipx : on le régénère
        subprocess.run([sys.executable, "-m", "timekeeper.cli", "install-app"], capture_output=True,
                       timeout=60, stdin=subprocess.DEVNULL)
    return None


def describe() -> str:
    """« 0.2.0 (commit abc1234) »."""
    num, commit, _ = installed()
    return f"{num} (commit {commit[:7]})" if commit else num


def help_text() -> str:
    """Guide d'utilisation dans la langue active (AIDE.md ou HELP.md)."""
    from importlib.resources import files
    name = "AIDE.md" if lang() == "fr" else "HELP.md"
    return files("timekeeper").joinpath(name).read_text(encoding="utf-8")
