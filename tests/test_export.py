import locale
from datetime import datetime

from timekeeper import engine as E
from timekeeper.export import render_month

A = "Site vitrine : création workflow"
B = "Documentation des procédures : analyse de l'existant"
NOW = datetime.fromisoformat("2026-12-05T12:00:00+01:00").astimezone()


def ev(ts, event, **kw):
    return {"ts": f"2026-11-{ts}:00+01:00", "event": event, **kw}


SPEC_EXAMPLE = [
    ev("26T09:00", "START", job=A),
    ev("26T09:40", "COMMENT", job=A, text="Maquette validée avec le client"),
    ev("26T10:00", "NEW_JOB", job=B),
    ev("26T12:30", "PAUSE"),
    ev("26T13:30", "RESUME"),
    ev("26T14:00", "NEW_JOB", job=A),
    ev("26T15:00", "STOP"),
]
CFG = {"nom": "ACME", "date_depart": "2026-09-01",
       "forfaits": [{"depuis": "2026-09", "jours": 7.5, "heures_par_jour": 7}]}


def test_export_exemple_spec():
    md, days, done = render_month(CFG, E.replay(SPEC_EXAMPLE), 2026, 11, NOW)
    assert md == """# Time sheet ACME : novembre 2026

### Jeudi 26 novembre 2026 | Total jour 5h00
- Site vitrine : création workflow = 2h00
  - Maquette validée avec le client
- Documentation des procédures : analyse de l'existant = 3h00

---

## Récapitulatif de novembre 2026
- Heures prévues au forfait : 52h30
- Heures effectuées : 5h00
- Écart au forfait : -47h30
"""
    assert (days, done) == (1, 300)


def test_export_ordre_chronologique_et_autre_mois_exclu():
    events = [ev("27T09:00", "START", job=A), ev("27T10:00", "STOP"),
              ev("26T09:00", "START", job=B), ev("26T09:30", "STOP"),   # ligne plus tardive, jour antérieur
              {"ts": "2026-12-01T09:00:00+01:00", "event": "START", "job": A},
              {"ts": "2026-12-01T10:00:00+01:00", "event": "STOP"}]
    md, days, done = render_month(CFG, E.replay(events), 2026, 11, NOW)
    assert md.index("Jeudi 26") < md.index("Vendredi 27")
    assert "décembre" not in md and (days, done) == (2, 90)


def test_commentaire_sans_temps_ligne_zero():
    events = [ev("26T09:00", "START", job=A), ev("26T10:00", "STOP"),
              ev("27T08:00", "COMMENT", job=A, text="Relance envoyée")]
    md, days, _ = render_month(CFG, E.replay(events), 2026, 11, NOW)
    assert "### Vendredi 27 novembre 2026 | Total jour 0h00\n- " + A + " = 0h00\n  - Relance envoyée" in md
    assert days == 2


def test_sans_forfait_recap_reduit():
    cfg = {**CFG, "forfaits": [{"depuis": "2026-09", "jours": 0, "heures_par_jour": 7}]}
    md, _, _ = render_month(cfg, E.replay(SPEC_EXAMPLE), 2026, 11, NOW)
    assert md.endswith("## Récapitulatif de novembre 2026\n- Heures effectuées : 5h00\n")


def test_somme_des_lignes_egale_aux_totaux():
    # 3 jobs de 40 s chacun : chaque ligne arrondie à 1 min, total jour = 3 min (pas 2).
    events = [{"ts": "2026-11-26T09:00:00+01:00", "event": "START", "job": "X"},
              {"ts": "2026-11-26T09:00:40+01:00", "event": "NEW_JOB", "job": "Y"},
              {"ts": "2026-11-26T09:01:20+01:00", "event": "NEW_JOB", "job": "Z"},
              {"ts": "2026-11-26T09:02:00+01:00", "event": "STOP"}]
    md, _, done = render_month(CFG, E.replay(events), 2026, 11, NOW)
    assert "Total jour 0h03" in md and done == 3


def test_dates_francaises_independantes_de_la_locale():
    old = locale.setlocale(locale.LC_TIME)
    try:
        for name in ("en_US.UTF-8", "C.UTF-8", "C"):   # selon les locales installées
            try:
                locale.setlocale(locale.LC_TIME, name)
                break
            except locale.Error:
                continue
        md, _, _ = render_month(CFG, E.replay(SPEC_EXAMPLE), 2026, 11, NOW)
    finally:
        locale.setlocale(locale.LC_TIME, old)
    assert "Jeudi 26 novembre 2026" in md


def test_lignes_zero_masquees_sauf_commentaire():
    events = [{"ts": "2026-11-26T09:00:00+01:00", "event": "START", "job": "X"},
              {"ts": "2026-11-26T09:00:20+01:00", "event": "NEW_JOB", "job": "Y"},   # X = 20 s
              {"ts": "2026-11-26T10:00:00+01:00", "event": "STOP"},
              {"ts": "2026-11-27T09:00:00+01:00", "event": "START", "job": "Z"},     # jour à 10 s seulement
              {"ts": "2026-11-27T09:00:10+01:00", "event": "STOP"}]
    md, days, _ = render_month(CFG, E.replay(events), 2026, 11, NOW)
    assert "- X =" not in md and "- Y = 1h00" in md
    assert "Vendredi 27" not in md and days == 1


def test_commits_git_dans_l_export(tmp_path):
    import subprocess
    from datetime import date
    from timekeeper.export import git_commits

    def git(*args, when=None, author="moi <moi@ex.fr>"):
        env = {"PATH": "/usr/bin:/bin:/opt/homebrew/bin", "HOME": str(tmp_path),
               "GIT_AUTHOR_NAME": author.split(" <")[0], "GIT_AUTHOR_EMAIL": author.split("<")[1][:-1],
               "GIT_COMMITTER_NAME": "moi", "GIT_COMMITTER_EMAIL": "moi@ex.fr"}
        if when:
            env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = when
        subprocess.run(["git", *args], cwd=tmp_path, env=env, check=True, capture_output=True)

    def commit(path, msg, when, **kw):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(msg)
        git("add", "-A", when=when)
        git("commit", "-m", msg, when=when, **kw)

    git("init", "-q")
    git("config", "user.email", "moi@ex.fr")
    commit("a.py", "Ajout export PDF", "2026-11-26T10:00:00+01:00")
    commit("b.py", "Correction prorata", "2026-11-26T16:00:00+01:00")
    commit("timesheets/2026-11.md", "Feuille de temps", "2026-11-26T18:00:00+01:00")   # données : exclu
    commit("c.py", "Travail d'un collègue", "2026-11-26T17:00:00+01:00", author="lui <lui@ex.fr>")
    commit("d.py", "Mois suivant", "2026-12-01T09:00:00+01:00")

    commits = git_commits(tmp_path, 2026, 11)
    assert list(commits) == [date(2026, 11, 26)]
    assert [c[8:] for c in commits[date(2026, 11, 26)]] == ["Ajout export PDF", "Correction prorata"]

    md, _, _ = render_month(CFG, E.replay(SPEC_EXAMPLE), 2026, 11, NOW, commits)
    assert "\n\n*Commits :*\n- `" in md and "` Correction prorata\n" in md
    assert git_commits(tmp_path / "pas-un-repo", 2026, 11) == {}



# --- Classeur Excel ---------------------------------------------------------------
# Les formules du classeur sont recalculées ici (petit évaluateur limité aux fonctions
# utilisées) : les totaux d'Excel doivent être ceux de l'export .md.

import re  # noqa: E402
import zipfile  # noqa: E402
import xml.etree.ElementTree as ET  # noqa: E402

M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def load_xlsx(path):
    """{onglet: {"A1": (valeur, formule)}} lu dans le XML ; chaque partie doit être du XML valide."""
    out = {}
    with zipfile.ZipFile(path) as z:
        for f in z.namelist():
            ET.fromstring(z.read(f))
        sheets = ET.fromstring(z.read("xl/workbook.xml")).find(f"{M}sheets")
        for i, sh in enumerate(sheets, 1):
            cells = {}
            for c in ET.fromstring(z.read(f"xl/worksheets/sheet{i}.xml")).iter(f"{M}c"):
                t, v, f_ = c.find(f"{M}is/{M}t"), c.find(f"{M}v"), c.find(f"{M}f")
                val = t.text if t is not None else (v.text if c.get("t") == "str" else
                                                    float(v.text) if v is not None else None)
                cells[c.get("r")] = (val, f_.text if f_ is not None else None)
            out[sh.get("name")] = cells
    return out


class Vec(list):
    def __mul__(self, other):
        return Vec(float(a or 0) * float(b or 0) for a, b in zip(self, other))
    __rmul__ = __mul__


class Book:
    def __init__(self, cells):
        self.cells = cells

    def value(self, sheet, ref):
        val, f = self.cells[sheet].get(ref.replace("$", ""), (None, None))
        return self.eval(sheet, f) if f else val

    def rng(self, sheet, a, b):
        (ca, ra), (cb, rb) = [re.match(r"\$?([A-Z]+)\$?(\d+)", x).groups() for x in (a, b)]
        assert ca == cb
        return Vec(self.value(sheet, f"{ca}{r}") for r in range(int(ra), int(rb) + 1))

    def eval(self, sheet, formula):
        def sheet_ref(m):
            sh = m.group(1) or sheet
            return f'B.rng("{sh}","{m.group(2)}","{m.group(3)}")' if m.group(3) else f'B.value("{sh}","{m.group(2)}")'
        py = re.sub(r"(?:'([^']+)'!)?(\$?[A-Z]+\$?\d+)(?::(\$?[A-Z]+\$?\d+))?", sheet_ref, formula)
        py = re.sub(r"(?<![<>=!])=(?!=)", "==", py)
        env = {"B": self, "SUM": lambda r: sum(x or 0 for x in r),
               "SUMIFS": lambda s, c, k: sum(x or 0 for x, y in zip(s, c) if (y not in (None, "")) == (k == "<>")),
               "COUNTIFS": lambda a, k1, c, k2: sum(1 for x, y in zip(a, c)
                                                    if isinstance(x, float) and x > 0 and y in (None, "")),
               "SUMPRODUCT": lambda v: sum(v), "EXACT": lambda r, x: Vec(1.0 if y == x else 0.0 for y in r),
               "IF": lambda c, a, b: a if c else b}
        return eval(py, env)


def hm(s):
    h, m = s.split("h")
    return int(h) * 60 + int(m)


def md_totals(md):
    """Totaux lus dans l'export .md : par jour, par job, et total du mois."""
    days, jobs = [], {}
    for line in md.splitlines():
        if line.startswith("### "):
            days.append(hm(line.rsplit(" ", 1)[1]))
        elif re.match(r"- .+ = \d+h\d\d$", line):
            job, t = line[2:].rsplit(" = ", 1)
            jobs[job] = jobs.get(job, 0) + hm(t)
        elif line.startswith("- Heures effectuées"):
            month = hm(line.rsplit(" ", 1)[1])
    return days, jobs, month


def xlsx_totals(path):
    """Mêmes totaux, recalculés à partir des formules du classeur (et valeurs stockées vérifiées)."""
    cells = load_xlsx(path)
    book, d, r = Book(cells), cells["Détail"], cells["Récapitulatif"]
    minutes = lambda sh, ref: round(book.value(sh, ref) * 1440)   # noqa: E731
    for sh, cs in cells.items():   # la valeur stockée (aperçus) est celle de la formule
        for ref, (val, f) in cs.items():
            if f and not isinstance(val, str):
                assert abs(book.eval(sh, f) - val) < 1e-9, (sh, ref, f)
    days = [minutes("Détail", f"D{row}") for row in range(5, 200)
            if d.get(f"D{row}", (0, ""))[1] and d[f"D{row}"][1].startswith("SUM(")]
    month = minutes("Détail", next(k for k, (v, f) in d.items() if f and f.startswith("SUMIFS")))
    projects, jobs, current = {}, {}, None
    for row in range(1, 200):
        lab, f = r.get(f"A{row}", (None, None))[0], r.get(f"B{row}", (None, ""))[1] or ""
        if "EXACT" in f and f.count("EXACT") == 1:
            current = lab
            projects[lab] = minutes("Récapitulatif", f"B{row}")
        elif f.count("EXACT") == 2:
            jobs[(current, lab)] = minutes("Récapitulatif", f"B{row}")
    total_row = max(int(k[1:]) for k, (v, f) in r.items() if k.startswith("A") and v == "Total")
    assert minutes("Récapitulatif", f"B{total_row}") == month
    return days, projects, jobs, month, cells


C = "Construction du référentiel"
V = "Veille : création workflow"
REAL = [
    ev("02T09:00", "START", job=f"{C} : analyse de l'existant"),
    ev("02T09:10", "COMMENT", job=f"{C} : analyse de l'existant", text="Relecture des procédures"),
    ev("02T09:11", "COMMENT", job=f"{C} : analyse de l'existant", text="Point avec la qualité\nCompte rendu envoyé"),
    ev("02T11:47:20", "NEW_JOB", job=V),                     # 2h47m20 -> 2h47
    ev("02T12:30:40", "PAUSE"),                              # V : 43m20 + 1h00m30 = 1h43m50 -> 1h44
    ev("02T14:00", "RESUME"),
    ev("02T15:00:30", "NEW_JOB", job="Appel client"),        # job sans projet ; 19m30 -> 0h20
    ev("02T15:20", "STOP"),
    ev("02T15:21", "COMMENT", job="Appel client", text="Session Claude Code : 3 messages", source="claude"),
    ev("03T23:00", "START", job=V),                          # passe minuit : coupé en deux jours
    ev("04T01:30", "STOP"),
    ev("05T10:00", "START", job="Veille : Création workflow"),   # ne diffère que par la majuscule
    ev("05T10:45", "STOP"),
]
PRORATA = {"nom": "ACME", "date_depart": "2026-11-16",
           "forfaits": [{"depuis": "2026-11", "jours": 7.5, "heures_par_jour": 7}]}


def export(tmp_path, events, cfg=PRORATA):
    from timekeeper.export import write_month
    md_path, _, _ = write_month(tmp_path, cfg, E.replay(events), 2026, 11, NOW)
    return md_path.read_text(encoding="utf-8"), md_path.with_suffix(".xlsx")


def test_excel_totaux_egaux_au_markdown(tmp_path):
    md, path = export(tmp_path, REAL)
    md_days, md_jobs, md_month = md_totals(md)
    days, projects, jobs, month, cells = xlsx_totals(path)
    assert days == md_days and month == md_month == 167 + 104 + 20 + 60 + 90 + 45
    from timekeeper.export import split_job
    assert jobs == {split_job(j): m for j, m in md_jobs.items()}
    by_project = {}
    for j, m in md_jobs.items():
        by_project[split_job(j)[0]] = by_project.get(split_job(j)[0], 0) + m
    assert projects == by_project
    assert list(cells) == ["Récapitulatif", "Détail"]


def test_excel_forfait_au_prorata(tmp_path):
    _, path = export(tmp_path, REAL)
    r = load_xlsx(path)["Récapitulatif"]
    plan = E.planned_minutes(PRORATA, 2026, 11)
    assert r["B8"][0] == f"7,5 jours × 7 h = 52h30, premier mois au prorata : {E.fmt_hm(plan)}"
    labels = [v for k, (v, f) in r.items() if k.startswith("A")]
    assert {"Heures prévues au forfait", "Écart au forfait", "Consommation du forfait"} <= set(labels)
    assert r["B13"] == (plan / 1440, f"{plan}/1440")


def test_excel_mois_sans_forfait(tmp_path):
    cfg = {**PRORATA, "forfaits": [{"depuis": "2026-11", "jours": 0, "heures_par_jour": 7}]}
    md, path = export(tmp_path, REAL, cfg)
    r = load_xlsx(path)["Récapitulatif"]
    labels = {v for k, (v, f) in r.items() if k.startswith("A")}
    assert r["B8"][0] == "Pas de forfait"
    assert not labels & {"Heures prévues au forfait", "Écart au forfait", "Consommation du forfait"}
    assert xlsx_totals(path)[3] == md_totals(md)[2]


def test_excel_job_sans_projet_et_commentaires(tmp_path):
    _, path = export(tmp_path, REAL)
    d = load_xlsx(path)["Détail"]
    rows = {v: k[1:] for k, (v, f) in d.items() if k.startswith("C")}
    assert d["B" + rows["Appel client"]][0] == "Général"
    assert d["E" + rows["analyse de l'existant"]][0] == (
        "Relecture des procédures\nPoint avec la qualité\nCompte rendu envoyé")
    assert all("Session Claude Code" not in str(v) for v, f in d.values())   # résumé de session écarté
    r = load_xlsx(path)["Récapitulatif"]
    assert "Général" in {v for k, (v, f) in r.items() if k.startswith("A")}


def test_excel_en_anglais(tmp_path):
    from timekeeper import i18n
    i18n.set_lang("en", save=False)
    try:
        _, path = export(tmp_path, REAL)
    finally:
        i18n.set_lang("fr", save=False)
    cells = load_xlsx(path)
    assert list(cells) == ["Summary", "Details"]
    assert cells["Summary"]["A2"][0] == "ACME · November 2026"


def test_excel_mention_du_blog(tmp_path):
    _, path = export(tmp_path, REAL)
    for name, cells in load_xlsx(path).items():
        blog = [(v, f) for v, f in cells.values() if f and f.startswith("HYPERLINK(")]
        assert len(blog) == 1, name
        v, f = blog[0]
        assert v.startswith("« Shaping Ethical AI | L'IA dans tous ses états », la chronique")
        assert v.endswith("https://www.buschini.com") and '"https://www.buschini.com"' in f
