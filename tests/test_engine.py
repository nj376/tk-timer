from datetime import date

import pytest

from timekeeper import engine as E
from timekeeper import store


def ev(ts, event, **kw):
    full = ts if len(ts) > 8 else f"2026-11-{ts}:00+01:00"   # "26T09:00" ou ISO complet
    return {"ts": full, "event": event, **kw}


def at(s):  # "26T10:00" -> datetime local
    return E.parse_ts(f"2026-11-{s}:00+01:00")


A = "Site vitrine : création workflow"
B = "Documentation ACME : analyse de l'existant"

SPEC_EXAMPLE = [
    ev("26T09:00", "START", job=A),
    ev("26T09:40", "COMMENT", job=A, text="Maquette validée avec le client"),
    ev("26T10:00", "NEW_JOB", job=B),
    ev("26T12:30", "PAUSE"),
    ev("26T13:30", "RESUME"),
    ev("26T14:00", "NEW_JOB", job=A),
    ev("26T15:00", "STOP"),
]


def lines(events, now="30T12:00"):
    return E.day_lines(E.replay(events).segments, at(now))


def test_exemple_spec_pauses_exclues_et_agregation():
    st = E.replay(SPEC_EXAMPLE)
    assert st.status == E.ARRETE and st.job == A
    assert lines(SPEC_EXAMPLE) == {date(2026, 11, 26): {A: 120, B: 180}}
    assert st.comments[0][1:3] == (A, "Maquette validée avec le client")
    assert st.jobs == [A, B]


def test_cumuls_jour_mois_depuis_debut():
    events = [
        ev("2026-10-30T09:00:00+01:00", "START", job=A), ev("2026-10-30T10:00:00+01:00", "STOP"),
        ev("26T09:00", "START", job=A), ev("26T11:00", "STOP"),
        ev("30T08:00", "START", job=A),   # en cours, compte jusqu'à maintenant
    ]
    t = E.totals(lines(events, "30T08:45"), date(2026, 11, 30))
    assert (t.today, t.month, t.all) == (45, 165, 225)


def test_new_job_pendant_une_pause_redemarre():
    events = [ev("26T09:00", "START", job=A), ev("26T10:00", "PAUSE"),
              ev("26T10:30", "NEW_JOB", job=B), ev("26T11:00", "STOP")]
    st = E.replay(events)
    assert [(s.job, s.start, s.end) for s in st.segments] == [
        (A, at("26T09:00"), at("26T10:00")), (B, at("26T10:30"), at("26T11:00"))]


def test_new_job_timer_arrete_change_seulement_le_job():
    st = E.replay([ev("26T09:00", "NEW_JOB", job=B)])
    assert st.status == E.ARRETE and st.job == B and st.segments == []
    st = E.replay([ev("26T09:00", "NEW_JOB", job=B), ev("26T09:10", "START")])
    assert st.current.job == B


def test_passage_minuit_et_changement_de_mois():
    events = [ev("30T23:00", "START", job=A),
              ev("2026-12-01T01:00:00+01:00", "STOP")]
    assert lines(events) == {date(2026, 11, 30): {A: 60}, date(2026, 12, 1): {A: 60}}


def test_timer_reste_ouvert_compte_jusqua_maintenant():
    st = E.replay([ev("26T09:00", "START", job=A)])
    assert st.status == E.EN_COURS and st.current.end is None
    assert E.day_lines(st.segments, at("26T09:30")) == {date(2026, 11, 26): {A: 30}}


def test_stop_dans_le_passe_ordre_du_fichier():
    # STOP --at écrit plus tard avec une heure passée : traité dans l'ordre du fichier.
    events = [ev("26T09:00", "START", job=A), ev("26T18:12", "AUTO_STOP")]
    assert lines(events) == {date(2026, 11, 26): {A: 552}}
    # Heure antérieure au début : ramenée au début (segment vide, ignoré).
    assert E.replay([ev("26T09:00", "START", job=A), ev("26T08:00", "STOP")]).segments == []


def test_corrections_replace_delete_add():
    events = SPEC_EXAMPLE + [
        {"ts": "2026-11-27T08:00:00+01:00", "event": "CORRECTION", "action": "replace",
         "target": "2026-11-26T09:00:00+01:00", "start": "2026-11-26T08:30:00+01:00",
         "end": "2026-11-26T10:00:00+01:00", "job": A},
        {"ts": "2026-11-27T08:01:00+01:00", "event": "CORRECTION", "action": "delete",
         "target": "2026-11-26T14:00:00+01:00"},
        {"ts": "2026-11-27T08:02:00+01:00", "event": "CORRECTION", "action": "add",
         "start": "2026-11-25T14:00:00+01:00", "end": "2026-11-25T15:15:00+01:00", "job": "Autre"},
        {"ts": "2026-11-27T08:03:00+01:00", "event": "CORRECTION", "action": "delete",
         "target": "2020-01-01T00:00:00+01:00"},   # cible absente : ignorée
    ]
    assert lines(events) == {date(2026, 11, 25): {"Autre": 75},
                             date(2026, 11, 26): {A: 90, B: 180}}


def test_arrondi_par_ligne_et_somme_exacte():
    events = [
        {"ts": "2026-11-26T09:00:00+01:00", "event": "START", "job": A},
        {"ts": "2026-11-26T09:00:30+01:00", "event": "NEW_JOB", "job": B},  # A = 30 s -> 1 min
        {"ts": "2026-11-26T09:01:29+01:00", "event": "STOP"},              # B = 59 s -> 1 min
    ]
    l = lines(events)
    assert l == {date(2026, 11, 26): {A: 1, B: 1}}
    assert E.totals(l, date(2026, 11, 26)).today == 2


def test_alertes_rejouees():
    st = E.replay([{"ts": "2026-11-26T09:00:00+01:00", "event": "ALERT", "month": "2026-11", "level": 80}])
    assert ("2026-11", 80) in st.alerts


def test_normalisation_job():
    assert E.normalize_job("  Projet:activité   longue ") == "Projet : activité longue"
    assert E.normalize_job("Projet   :  a : b") == "Projet : a : b"
    assert E.normalize_job("Sans séparateur") == "Sans séparateur"
    assert E.short_job("Projet : activité") == "activité"


# --- Forfait ---

def cfg(depart="2026-09-01", forfaits=None):
    return {"date_depart": depart,
            "forfaits": forfaits or [{"depuis": depart[:7], "jours": 7.5, "heures_par_jour": 7}]}


def test_forfait_calcul_et_prorata():
    c = cfg("2026-11-16")
    assert E.planned_minutes(c, 2026, 12) == 52 * 60 + 30
    assert E.planned_minutes(c, 2026, 11) == 27 * 60 + 30   # 52,5 × 11/21
    assert E.planned_minutes(c, 2026, 10) is None            # avant le départ


def test_forfait_zero_et_historique():
    c = cfg(forfaits=[{"depuis": "2026-09", "jours": 7.5, "heures_par_jour": 7},
                      {"depuis": "2027-01", "jours": 0, "heures_par_jour": 7},
                      {"depuis": "2027-03", "jours": 10, "heures_par_jour": 8}])
    assert E.planned_minutes(c, 2026, 12) == 3150
    assert E.planned_minutes(c, 2027, 2) is None
    assert E.planned_minutes(c, 2027, 6) == 4800


def test_ecart_et_pourcentage():
    assert E.fmt_ecart(450) == "+7h30" and E.fmt_ecart(-630) == "-10h30"
    assert E.percent(40 * 60 + 24, 3150) == 76


def test_set_forfait_ajoute_ou_remplace_une_periode():
    c = cfg()
    store.set_forfait(c, "2027-01", jours=10)
    store.set_forfait(c, "2027-01", heures=8)   # même mois : remplacée, jours conservés
    assert c["forfaits"] == [{"depuis": "2026-09", "jours": 7.5, "heures_par_jour": 7},
                             {"depuis": "2027-01", "jours": 10, "heures_par_jour": 8}]


@pytest.mark.parametrize("s,v", [("7", 7), ("7,25", 7.25), ("7.5", 7.5), ("0", 0), ("10,75", 10.75)])
def test_jours_par_quarts_acceptes(s, v):
    assert store.parse_jours(s) == v


@pytest.mark.parametrize("s", ["7,3", "-1", "abc", "", "nan", "inf"])
def test_jours_refuses(s):
    with pytest.raises(ValueError, match="quarts"):
        store.parse_jours(s)


@pytest.mark.parametrize("s", ["0", "25", "7.5", "x"])
def test_heures_refusees(s):
    with pytest.raises(ValueError):
        store.parse_heures(s)


def test_dates_francaises_sans_locale():
    assert E.fr_date(date(2026, 11, 26)) == "Jeudi 26 novembre 2026"
    assert E.fr_month(2026, 8) == "août 2026"
    assert E.fmt_hm(342) == "5h42" and E.fmt_hms(3725) == "01:02:05"
