"""Traduction : chaque texte passé à tr() a sa version anglaise, et l'anglais s'affiche bien."""
import ast
import string
from pathlib import Path

import pytest

from timekeeper import i18n

PKG = Path(i18n.__file__).parent


def literals():
    for f in sorted(PKG.glob("*.py")):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "tr":
                assert isinstance(n.args[0], ast.Constant), f"{f.name}:{n.lineno} tr() sans texte littéral"
                yield n.args[0].value


def fields(s):
    return {f for _, f, _, _ in string.Formatter().parse(s) if f}


def test_chaque_texte_a_sa_traduction():
    found = set(literals())
    assert not sorted(found - set(i18n.EN)), "sans traduction anglaise"
    assert not sorted(set(i18n.EN) - found), "traductions inutilisées"
    for fr, en in i18n.EN.items():
        assert fields(fr) == fields(en), fr


def test_aide_dans_les_deux_langues():
    assert (PKG / "AIDE.md").read_text(encoding="utf-8").startswith("#")
    assert (PKG / "HELP.md").read_text(encoding="utf-8").startswith("#")


@pytest.fixture
def en(monkeypatch):
    i18n.set_lang("en", save=False)
    yield
    i18n.set_lang("fr", save=False)


def test_dates_et_nombres_en_anglais(en):
    from datetime import date
    from timekeeper import engine as E
    assert E.fr_date(date(2026, 11, 26)) == "Thursday 26 November 2026"
    assert i18n.num(7.5) == "7.5"
    assert i18n.tr("▶ Démarré : {job}", job="x") == "▶ Started: x"


def test_preference_enregistree(tmp_path, monkeypatch):
    monkeypatch.setattr(i18n, "PREFS", tmp_path / "prefs.json")
    monkeypatch.setattr(i18n, "_lang", None)   # restaurée à la fin du test
    monkeypatch.delenv("TK_LANG")
    i18n.set_lang("en")
    i18n._lang = None
    assert i18n.lang() == "en"
    monkeypatch.setenv("TK_LANG", "fr")   # la variable d'environnement prime
    i18n._lang = None
    assert i18n.lang() == "fr"
