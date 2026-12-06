"""Export mensuel, Markdown et Excel : des vues du time log, entièrement régénérées à chaque fois.

Le Markdown est le journal de travail (commits, résumés de session Claude Code compris) ;
le classeur Excel est la feuille de temps à archiver ou à remettre au client (sans eux).
"""
from __future__ import annotations

import calendar
import subprocess
from datetime import date, datetime
from pathlib import Path

from . import engine as E
from . import xlsx
from . import i18n
from .i18n import tr


DATA_DIRS = (".timekeeper/", "timesheets/")


def git_commits(root: Path, year: int, month: int) -> dict[date, list[str]]:
    """Commits du mois (« abc1234 message »), par jour, dans l'ordre chronologique.

    Seulement ceux de l'utilisateur Git du repo, sans les merges ni les commits qui ne
    touchent que les données du time keeper. Pas de Git ou erreur : aucun commit.
    """
    nxt = date(year + month // 12, month % 12 + 1, 1)
    cmd = ["git", "-C", str(root), "log", "--no-merges", "--name-only",
           f"--since={date(year, month, 1).isoformat()} 00:00", f"--until={nxt.isoformat()} 00:00",
           "--pretty=format:%x00%aI%x09%h %s"]
    try:
        email = subprocess.run(["git", "-C", str(root), "config", "user.email"],
                               capture_output=True, text=True, timeout=5).stdout.strip()
        if email:
            cmd.append(f"--author={email}")
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return {}
    commits: dict[date, list[str]] = {}
    for block in reversed(out.split("\0")[1:]):   # git log : du plus récent au plus ancien
        head, _, files = block.partition("\n")
        ts, _, subject = head.partition("\t")
        paths = [f for f in files.splitlines() if f.strip()]
        if paths and all(p.startswith(DATA_DIRS) for p in paths):
            continue   # commit des feuilles de temps elles-mêmes
        try:
            d = E.parse_ts(ts).date()
        except ValueError:
            continue
        if (d.year, d.month) == (year, month):
            commits.setdefault(d, []).append(subject.strip())
    return commits


def month_data(st: E.State, year: int, month: int, now: datetime, sessions: bool = True):
    """({jour: {job: minutes}}, {jour: {job: [commentaires]}}), jours dans l'ordre chronologique.

    Lignes à 0h00 (segments de moins de 30 s) masquées, sauf si elles portent un commentaire.
    `sessions=False` écarte les résumés de session Claude Code.
    """
    lines = {}
    for d, jobs in E.day_lines(st.segments, now).items():
        kept = {j: m for j, m in jobs.items() if m}
        if (d.year, d.month) == (year, month) and kept:
            lines[d] = kept
    comments: dict = {}
    for ts, job, text, source in sorted(st.comments, key=lambda c: c[0]):
        d = ts.date()
        if (d.year, d.month) == (year, month) and (sessions or source != "claude"):
            comments.setdefault(d, {}).setdefault(job, []).append(text)
            lines.setdefault(d, {}).setdefault(job, 0)   # job sans temps ce jour : ligne = 0h00
    return dict(sorted(lines.items())), comments


def render_month(config: dict, st: E.State, year: int, month: int, now: datetime,
                 commits: dict[date, list[str]] | None = None) -> tuple[str, int, int]:
    """Renvoie (markdown, nombre de jours, minutes effectuées) pour le mois.

    `commits` : commits Git par jour, listés sous les jours travaillés.
    """
    lines, comments = month_data(st, year, month, now)
    tokens = {d: jobs for d, jobs in st.tokens.items() if (d.year, d.month) == (year, month)}

    titre = E.fr_month(year, month)
    out = [tr("# Time sheet {nom} : {month}", nom=config["nom"], month=titre), ""]
    done = 0
    for d in sorted(set(lines) | set(tokens)):
        jobs = lines.get(d, {})
        total = sum(jobs.values())
        done += total
        out.append(tr("### {day} | Total jour {t}", day=E.fr_date(d), t=E.fmt_hm(total)))
        for job, minutes in jobs.items():
            out.append(f"- {job} = {E.fmt_hm(minutes)}")
            out += [f"  - {c}" for c in comments.get(d, {}).get(job, [])]
        if d in tokens:
            out += ["", tr("*Tokens Claude Code :*")]
            out += [f"- {p} : {fmt_tok(t)}" for p, t in by_project(tokens[d].items()).items()]
        if commits and commits.get(d):
            out += ["", tr("*Commits :*")]
            out += [f"- `{c[:7]}`{c[7:]}" for c in commits[d]]
        out.append("")

    out += ["---", "", tr("## Récapitulatif de {month}", month=titre)]
    plan = E.planned_minutes(config, year, month)
    if plan:
        out.append(tr("- Heures prévues au forfait : {t}", t=E.fmt_hm(plan)))
    out.append(tr("- Heures effectuées : {t}", t=E.fmt_hm(done)))
    if plan:
        out.append(tr("- Écart au forfait : {t}", t=E.fmt_ecart(done - plan)))
    if tokens:
        month_tok = by_project(jv for jobs in tokens.values() for jv in jobs.items())
        end = date(year, month, calendar.monthrange(year, month)[1])
        cumul = by_project(jv for d, jobs in st.tokens.items() if d <= end for jv in jobs.items())
        tot = [sum(t[i] for t in month_tok.values()) for i in (0, 1)]
        out.append(tr("- Tokens Claude Code du mois : {t}", t=fmt_tok(tot)))
        out += ["  - " + tr("{p} : {t} (depuis le début : {c})", p=p, t=fmt_tok(t), c=fmt_tok(cumul[p]))
                for p, t in month_tok.items()]
    return "\n".join(out) + "\n", len(lines), done


def fmt_tok(t: list[int]) -> str:
    return tr("{i} en entrée, {o} en sortie", i=E.fmt_tokens(t[0]), o=E.fmt_tokens(t[1]))


def by_project(items) -> dict[str, list[int]]:
    """(job, [entrée, sortie])… -> {projet: [entrée, sortie]}, projets par ordre alphabétique."""
    out: dict[str, list[int]] = {}
    for job, (tin, tout) in items:
        t = out.setdefault(split_job(job)[0], [0, 0])
        t[0] += tin
        t[1] += tout
    return dict(sorted(out.items()))


# --- Classeur Excel (présentation de référence : docs/excel/exemple-2026-11-ACME.xlsx) ------

# Charte U-CIE (www.u-cie.com) : encre, rouge d'accent du logo, gris et fonds clairs du site.
ENCRE, ROUGE, GRIS_TEXTE, GRIS = "14171C", "E2001A", "4A5059", "8A929C"
GRIS_LIGNE, FOND_CLAIR, FOND_TITRE = "D5D9DE", "F5F6F4", "ECEEEB"
BLOG_URL = "https://www.buschini.com"
DUREE, DECIMAL, POURCENT, DATE_COURTE = '[h]"h"mm', "0.00", "0%", "dd/mm/yyyy"
ECART = "+0.00;-0.00;0.00"
FIN = xlsx.Side("thin", GRIS_LIGNE)
EPAIS = xlsx.Side("medium", ROUGE)        # filet des titres de section
EPAIS_TOTAL = xlsx.Side("medium", ENCRE)  # filet des lignes de total
F = xlsx.Font
RIGHT = xlsx.Align("right", "center", 1)
RIGHT_TOP = xlsx.Align("right", indent=1)   # récapitulatif : alignement vertical par défaut
LEFT = xlsx.Align("left", "center", 1)


def sans_projet() -> str:
    return tr("Général")


def split_job(job: str) -> tuple[str, str]:
    """« Projet : activité » -> (projet, activité) ; sans « : », projet = « Général »."""
    projet, sep, activite = job.partition(" : ")
    return (projet, activite) if sep else (sans_projet(), job)


def section(ws: xlsx.Sheet, r: int, titre: str, last: int, cols: list[str] = ()) -> None:
    """Titre de section souligné de rouge ; en-têtes de colonnes éventuels sur la même ligne (B, C…)."""
    ws.cell(r, 1, titre.upper(), font=F(9, True, color=ROUGE))
    for c, t in enumerate(cols, 2):
        ws.cell(r, c, t, font=F(9, True), align=RIGHT)
    for c in range(1, last + 1):
        ws.cell(r, c, border=xlsx.Border(bottom=EPAIS))
    ws.heights[r] = 20


def entete(ws: xlsx.Sheet, r: int, titres: list[str], aligns: list[str]) -> None:
    for c, (t, a) in enumerate(zip(titres, aligns), 1):
        ws.cell(r, c, t or None, font=F(9, True, color="FFFFFF"), fill=ENCRE, align=xlsx.Align(a, "center", 1))
    ws.heights[r] = 22


def blog(ws: xlsx.Sheet, r: int, last: int, height: float) -> None:
    """Mention discrète du blog, en bas de l'onglet, cliquable."""
    text = tr("« Shaping Ethical AI | L'IA dans tous ses états », la chronique qui explore ce que l'IA change dans nos têtes et dans nos vies. {url}", url=BLOG_URL)
    ws.merges.append(f"A{r}:{xlsx.col(last)}{r}")
    ws.cell(r, 1, text, formula=f'HYPERLINK("{BLOG_URL}","{text.replace(chr(34), chr(34) * 2)}")',
            font=F(8, italic=True, color=GRIS), align=xlsx.Align("left", "top", 1, wrap=True))
    ws.heights[r] = height


def onglet_detail(meta: dict, jours: list) -> tuple[xlsx.Sheet, dict]:
    ws = xlsx.Sheet(tr("Détail"), landscape=True, print_rows=(4, 4), freeze=4, footer=meta["footer"])
    ws.widths = dict(zip(range(1, 6), (14, 40, 40, 12, 50)))
    ws.cell(1, 1, meta["titre"], font=F(16, True))
    ws.cell(2, 1, meta["sous_titre"], font=F(9, color=GRIS_TEXTE))
    HEAD = 4
    entete(ws, HEAD, [tr("Date"), tr("Projet"), tr("Activité"), tr("Durée"), tr("Commentaire")],
           ["left", "left", "left", "right", "left"])
    date_longue = "[$-40C]dddd d mmmm yyyy" if meta["fr"] else "[$-809]dddd d mmmm yyyy"
    row = HEAD + 1
    for d, jobs in jours:
        # bande du jour : date en clair + total du jour
        ws.merges.append(f"A{row}:C{row}")
        ws.cell(row, 1, d, fmt=date_longue, font=F(10, True, color=ROUGE), align=LEFT)
        ws.cell(row, 4, sum(j[2] for j in jobs) / 1440, formula=f"SUM(D{row + 1}:D{row + len(jobs)})",
                fmt=DUREE, font=F(10, True, color=ROUGE), align=RIGHT)
        for c in range(1, 6):
            ws.cell(row, c, fill=FOND_CLAIR, border=xlsx.Border(top=FIN, bottom=FIN))
        ws.heights[row] = 20
        row += 1
        for projet, activite, minutes, comments in jobs:
            top = xlsx.Align("left", "top", 1, wrap=True)
            ws.cell(row, 1, d, fmt=DATE_COURTE, font=F(9, color=GRIS_TEXTE), align=top)
            ws.cell(row, 2, projet, font=F(10), align=top)
            ws.cell(row, 3, activite, font=F(10), align=top)
            ws.cell(row, 4, minutes / 1440, fmt=DUREE, font=F(10), align=xlsx.Align("right", "top", 1))
            ws.cell(row, 5, "\n".join(comments) or None, font=F(9, italic=True, color=GRIS_TEXTE), align=top)
            for c in range(1, 6):
                ws.cell(row, c, border=xlsx.Border(bottom=FIN))
            row += 1
    last = max(row - 1, HEAD + 1)
    row += 1
    done = sum(j[2] for _, jobs in jours for j in jobs)
    ws.cell(row, 1, tr("Total du mois"), font=F(11, True), align=xlsx.Align(indent=1))
    # Les bandes « jour » ont la colonne C vide (fusion A:C) : seules les lignes de job comptent.
    ws.cell(row, 4, done / 1440, formula=f'SUMIFS(D{HEAD + 1}:D{last},C{HEAD + 1}:C{last},"<>")',
            fmt=DUREE, font=F(11, True), align=xlsx.Align("right", indent=1))
    for c in range(1, 6):
        ws.cell(row, c, border=xlsx.Border(top=EPAIS_TOTAL), fill=FOND_TITRE)
    ws.heights[row] = 22
    blog(ws, row + 2, 5, 14)
    n = tr("Détail")
    rng = lambda c: f"'{n}'!${c}${HEAD + 1}:${c}${last}"   # noqa: E731
    return ws, {"total": f"'{n}'!$D${row}", "projet": rng("B"), "activite": rng("C"), "duree": rng("D"),
                "dates": rng("A")}


def onglet_recap(meta: dict, jours: list, refs: dict) -> xlsx.Sheet:
    ws = xlsx.Sheet(tr("Récapitulatif"), footer=meta["footer"])
    ws.widths = dict(zip(range(1, 5), (56, 15, 15, 16)))
    ws.cell(1, 1, "TIME SHEET", font=F(9, True, color=ROUGE))
    ws.cell(2, 1, meta["titre"], font=F(20, True))
    ws.heights[2] = 30
    ws.cell(3, 1, meta["sous_titre"], font=F(9, color=GRIS_TEXTE))
    plan, done, hpj = meta["prevu"], meta["fait"], meta["heures_par_jour"]

    r = 5
    section(ws, r, tr("Informations"), 4)
    infos = [(tr("Dossier"), meta["dossier"]), (tr("Période"), meta["periode"]),
             (tr("Forfait mensuel"), meta["forfait_libelle"] if plan else tr("Pas de forfait")),
             (tr("Heures par jour"), f"{hpj} h"),
             (tr("Document généré le"), meta["genere_le"])]
    for i, (lab, val) in enumerate(infos, r + 1):
        ws.cell(i, 1, lab, font=F(10, color=GRIS_TEXTE))
        ws.cell(i, 2, val, font=F(10, True), align=xlsx.Align("left"),
                fmt=DATE_COURTE if isinstance(val, date) else None)
    r += len(infos) + 2

    section(ws, r, tr("Synthèse du mois"), 4, [tr("Durée"), tr("Heures"), tr("Jours ({h}h)", h=hpj)])
    r += 1
    rows = {}
    lignes = ([("prevu", tr("Heures prévues au forfait"), f"{plan}/1440", plan)] if plan else []) + [
        ("fait", tr("Heures effectuées"), refs["total"], done), ("jours", tr("Jours travaillés"), None, None)]
    for key, lab, formule, minutes in lignes:
        ws.cell(r, 1, lab, font=F(10), align=LEFT)
        if key == "jours":
            ws.cell(r, 4, len(jours), formula=f'COUNTIFS({refs["dates"]},">0",{refs["activite"]},"")', fmt="0")
        else:
            ws.cell(r, 2, minutes / 1440, formula=formule, fmt=DUREE)
            ws.cell(r, 3, minutes / 60, formula=f"B{r}*24", fmt=DECIMAL)
            ws.cell(r, 4, minutes / 60 / hpj, formula=f"C{r}/{hpj}", fmt=DECIMAL)
        for c in range(1, 5):
            ws.cell(r, c, border=xlsx.Border(bottom=FIN))
            if c > 1:
                ws.cell(r, c, font=F(10), align=RIGHT_TOP)
        rows[key] = r
        r += 1
    if plan:
        p, e = rows["prevu"], rows["fait"]
        ws.cell(r, 1, tr("Écart au forfait"), font=F(10, True), align=LEFT)
        # Une durée négative s'affiche ##### dans Excel : l'écart en durée est un texte signé.
        ws.cell(r, 2, E.fmt_ecart(done - plan),
                formula=f'IF(B{e}-B{p}<0,"-","+")&TEXT(ABS(B{e}-B{p}),"[h]""h""mm")')
        ws.cell(r, 3, (done - plan) / 60, formula=f"C{e}-C{p}", fmt=ECART)
        ws.cell(r, 4, (done - plan) / 60 / hpj, formula=f"D{e}-D{p}", fmt=ECART)
        for c in range(1, 5):
            ws.cell(r, c, border=xlsx.Border(bottom=FIN))
            if c > 1:
                ws.cell(r, c, font=F(10, True), align=RIGHT_TOP)
        r += 1
        ws.cell(r, 1, tr("Consommation du forfait"), font=F(10, True), align=LEFT)
        ws.cell(r, 4, done / plan, formula=f"IF(B{p}=0,0,B{e}/B{p})", fmt=POURCENT, font=F(12, True, color=ROUGE),
                align=RIGHT_TOP)
        for c in range(1, 5):
            ws.cell(r, c, border=xlsx.Border(bottom=FIN))
        ws.heights[r] = 20
        r += 1
    r += 1

    section(ws, r, tr("Répartition par projet et par job"), 4, [tr("Durée"), tr("Heures"), tr("Part")])
    r += 1
    ordre: dict[str, dict[str, int]] = {}
    for _, jobs in jours:
        for projet, activite, minutes, _ in jobs:
            acts = ordre.setdefault(projet, {})
            acts[activite] = acts.get(activite, 0) + minutes
    total, dur, part = refs["total"], refs["duree"], lambda x: f"IF({refs['total']}=0,0,{x}/{refs['total']})"
    # EXACT plutôt que SUMIFS : sensible à la casse et sans jokers (* ? ~), la somme par job
    # reste celle du moteur même si deux jobs ne diffèrent que d'une majuscule.
    first_rows = []
    for projet, acts in ordre.items():
        pr = r
        first_rows.append(pr)
        sub = sum(acts.values())
        ws.cell(pr, 1, projet, font=F(10, True), align=LEFT)
        ws.cell(pr, 2, sub / 1440, formula=f"SUMPRODUCT(EXACT({refs['projet']},A{pr})*{dur})")
        r += 1
        for act, minutes in acts.items():
            ws.cell(r, 1, act, font=F(10), align=xlsx.Align("left", "center", 3, wrap=True))
            ws.cell(r, 2, minutes / 1440,
                    formula=f"SUMPRODUCT(EXACT({refs['projet']},$A${pr})*EXACT({refs['activite']},A{r})*{dur})")
            r += 1
        for rr in range(pr, r):
            bold = rr == pr
            m = ws.cells[(rr, 2)].value * 1440
            ws.cell(rr, 2, fmt=DUREE)
            ws.cell(rr, 3, m / 60, formula=f"B{rr}*24", fmt=DECIMAL)
            ws.cell(rr, 4, m / done if done else 0, formula=part(f"B{rr}"), fmt=POURCENT)
            for c in range(1, 5):
                ws.cell(rr, c, border=xlsx.Border(bottom=FIN), fill=FOND_CLAIR if bold else None)
                if c > 1:
                    ws.cell(rr, c, font=F(10, bold), align=RIGHT_TOP)
    ws.cell(r, 1, tr("Total"), font=F(11, True), align=LEFT)
    ws.cell(r, 2, done / 1440, formula="+".join(f"B{x}" for x in first_rows) or "0", fmt=DUREE)
    ws.cell(r, 3, done / 60, formula=f"B{r}*24", fmt=DECIMAL)
    ws.cell(r, 4, 1 if done else 0, formula=part(f"B{r}"), fmt=POURCENT)
    for c in range(1, 5):
        ws.cell(r, c, border=xlsx.Border(top=EPAIS_TOTAL), fill=FOND_TITRE)
        if c > 1:
            ws.cell(r, c, font=F(11, True), align=RIGHT_TOP)
    ws.heights[r] = 22
    blog(ws, r + 2, 4, 24)
    return ws


def render_xlsx(config: dict, st: E.State, year: int, month: int, now: datetime) -> tuple[list, str]:
    """(onglets Récapitulatif puis Détail, titre du document).

    Jours et jobs agrégés et arrondis par le moteur (mêmes lignes que l'export .md, sans les
    résumés de session) ; forfait du mois d'après l'historique des forfaits, prorata compris.
    """
    lines, comments = month_data(st, year, month, now, sessions=False)
    jours = [(d, [(*split_job(job), m, comments.get(d, {}).get(job, [])) for job, m in jobs.items()])
             for d, jobs in lines.items()]
    period = E.period_for(config, year, month) or config["forfaits"][0]
    plan = E.planned_minutes(config, year, month) or 0
    libelle = ""
    if plan:
        from .i18n import num
        full = round(period["jours"] * period["heures_par_jour"] * 60)
        libelle = tr("{d} jours × {h} h = {t}", d=num(period["jours"]), h=period["heures_par_jour"],
                     t=E.fmt_hm(full))
        if plan != full:
            libelle += tr(", premier mois au prorata : {t}", t=E.fmt_hm(plan))
    last = calendar.monthrange(year, month)[1]
    titre = f"{config['nom']} · {E.fr_month(year, month)}"
    meta = {
        "dossier": config["nom"], "titre": titre, "fr": i18n.lang() == "fr",
        "sous_titre": tr("Relevé du temps passé, généré par TK Time Keeper le {d}", d=f"{now:%d/%m/%Y}"),
        "periode": tr("du {a} au {b}", a=f"01/{month:02d}/{year}", b=f"{last:02d}/{month:02d}/{year}"),
        "forfait_libelle": libelle, "heures_par_jour": period["heures_par_jour"], "genere_le": now.date(),
        "prevu": plan, "fait": sum(m for jobs in lines.values() for m in jobs.values()),
        "footer": f"TK Time Keeper · {config['nom']}",
    }
    detail, refs = onglet_detail(meta, jours)
    return [onglet_recap(meta, jours, refs), detail], titre


def write_month(root: Path, config: dict, st: E.State, year: int, month: int,
                now: datetime) -> tuple[Path, int, int]:
    """Écrit timesheets/AAAA-MM.md et AAAA-MM.xlsx (atomiques). Renvoie (chemin .md, jours, minutes)."""
    md, days, done = render_month(config, st, year, month, now, git_commits(root, year, month))
    path = root / "timesheets" / f"{year:04d}-{month:02d}.md"
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(md, encoding="utf-8")
    tmp.replace(path)
    sheets, titre = render_xlsx(config, st, year, month, now)
    xlsx.write(path.with_suffix(".xlsx"), sheets, title=f"Time sheet {titre}", creator="TK Time Keeper")
    return path, days, done
