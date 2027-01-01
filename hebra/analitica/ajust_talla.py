"""Índex d'ajust de talla (v0.11): si un model talla petit, gran o com sempre, segons el provador.

Població: sessions de cabina del període amb proves vàlides (vegeu `sessions.py`).

Definicions:
  * Sessió amb dubte: a la mateixa sessió hi ha dues talles o més del mateix model i color.
  * Sessió decisiva: sessió amb dubte on s'ha comprat exactament UNA de les talles provades.
  * «Una més»: la talla comprada és la més gran de les provades. «Una menys»: la més petita.
    Si se'n proven tres i es compra la del mig, compta com a decisiva però no vota cap costat.
  * Veredicte (només amb >= `MIN_DECISIVES` sessions decisives):
      - «petit» si >= `LLINDAR` de les decisives es queden la talla més gran (agafa una talla més);
      - «gran» si >= `LLINDAR` es queden la més petita (agafa una talla menys);
      - «com_sempre» en la resta de casos.
  * `motiu_talla`: vegades que la fitxa NFC ha recollit el motiu «talla» per a aquest model (suport,
    no entra al càlcul).

A la fitxa NFC (`ajust_fitxa`) només s'ensenya el veredicte amb la mostra mínima i dels darrers
`DIES_FITXA` dies, sumant totes les botigues. Mai es diu res d'una persona: és un recompte per model.
"""

import sqlite3
from collections import Counter
from datetime import date, timedelta

from . import Filtre, base
from .sessions import _dubtes, _Sessio, _sessions

MIN_DECISIVES = 8
LLINDAR = 0.65
DIES_FITXA = 120

TEXT_FITXA = {
    "petit": {"ca": "Talla petit: la majoria agafa una talla més", "es": "Talla pequeño: la mayoría coge una talla más",
              "fr": "Taille petit : la plupart prennent une taille au-dessus",
              "en": "Runs small: most people go one size up"},
    "gran": {"ca": "Talla gran: la majoria agafa una talla menys", "es": "Talla grande: la mayoría coge una talla menos",
             "fr": "Taille grand : la plupart prennent une taille en dessous",
             "en": "Runs large: most people go one size down"},
    "com_sempre": {"ca": "Talla com sempre: agafa la teva talla habitual",
                   "es": "Talla como siempre: coge tu talla habitual",
                   "fr": "Taille normalement : prends ta taille habituelle",
                   "en": "True to size: take your usual size"},
}
NOTA_FITXA = {"ca": "Segons {n} persones que van dubtar entre dues talles al provador",
              "es": "Según {n} personas que dudaron entre dos tallas en el probador",
              "fr": "D'après {n} personnes qui ont hésité entre deux tailles en cabine",
              "en": "Based on {n} shoppers who tried two sizes in the fitting room"}


def _comptes(sess, dubtes) -> dict[str, dict]:
    """Per model: sessions del model, sessions amb dubte, decisives i vots «una més» / «una menys»."""
    out: dict[str, dict] = {}
    for s in sess:
        for m in s.models:
            out.setdefault(m, {"sessions_model": 0, "dubte": set(), "decisives": 0, "una_mes": 0, "una_menys": 0})
            out[m]["sessions_model"] += 1
    for s, model, color, talles in dubtes:
        r = out[model]
        r["dubte"].add(s.id)
        compres = [t for t in talles if s.per_variant[(model, color)][t]]
        if len(compres) != 1:
            continue
        r["decisives"] += 1
        if compres[0] == talles[-1]:
            r["una_mes"] += 1
        elif compres[0] == talles[0]:
            r["una_menys"] += 1
    return out


def veredicte(decisives: int, una_mes: int, una_menys: int) -> str | None:
    if decisives < MIN_DECISIVES:
        return None
    if una_mes / decisives >= LLINDAR:
        return "petit"
    if una_menys / decisives >= LLINDAR:
        return "gran"
    return "com_sempre"


def _text(nom: str, v: str | None, r: dict) -> str:
    d = r["decisives"]
    if v is None:
        falten = MIN_DECISIVES - d
        return (f"«{nom}»: encara poques sessions decisives ({d}); en calen {falten} més per dir com talla."
                if d else f"«{nom}»: ningú ha dubtat entre dues talles al període.")
    if v == "petit":
        return (f"«{nom}» talla petit: {base.pct_txt(r['una_mes'] / d)} de qui dubta entre dues talles "
                f"es queda la més gran ({d} sessions). Revisa el patró o avisa-ho a la fitxa i a la web.")
    if v == "gran":
        return (f"«{nom}» talla gran: {base.pct_txt(r['una_menys'] / d)} de qui dubta entre dues talles "
                f"es queda la més petita ({d} sessions). Revisa el patró o avisa-ho a la fitxa i a la web.")
    return f"«{nom}» talla com sempre: el dubte es reparteix ({d} sessions decisives)."


def _motius_talla(con: sqlite3.Connection, f: Filtre) -> Counter:
    files = con.execute(
        """SELECT k.model, COUNT(*) AS n FROM esdeveniment_nfc e JOIN catalog_sku k ON k.gtin = e.gtin
           WHERE e.tipus = 'motiu_no_compra' AND e.valor = 'talla' AND e.ts >= :des AND e.ts < :fins
             AND (:b IS NULL OR e.botiga_id = :b) GROUP BY k.model""", base.params(f)).fetchall()
    return Counter({r["model"]: r["n"] for r in files})


def ajust_talla(con: sqlite3.Connection, f: Filtre) -> dict:
    """`GET /ajust-talla`: com talla cada model segons les sessions amb dues talles del mateix model."""
    info = base.info_models(con)
    sess = _sessions(con, f)
    comptes = _comptes(sess, _dubtes(sess))
    motius = _motius_talla(con, f)
    models = []
    for m, r in comptes.items():
        v = veredicte(r["decisives"], r["una_mes"], r["una_menys"])
        nom = base.nom_model(info, m)
        models.append({
            "model": m, "nom": nom, "sessions_model": r["sessions_model"], "sessions_dubte": len(r["dubte"]),
            "pct_dubte": base.frac(len(r["dubte"]), r["sessions_model"]),
            "decisives": r["decisives"], "una_mes": r["una_mes"], "una_menys": r["una_menys"],
            "pct_una_mes": base.frac(r["una_mes"], r["decisives"]),
            "pct_una_menys": base.frac(r["una_menys"], r["decisives"]),
            "motiu_talla": motius.get(m, 0), "veredicte": v, "mostra_petita": v is None,
            "text": _text(nom, v, r)})
    ordre = {"petit": 0, "gran": 0, "com_sempre": 1, None: 2}
    models.sort(key=lambda x: (ordre[x["veredicte"]], -x["decisives"], -x["sessions_dubte"], x["model"]))
    n = Counter(x["veredicte"] for x in models)
    desajust = [x for x in models if x["veredicte"] in ("petit", "gran")]
    if desajust:
        text = (f"{base.plural(len(desajust), 'model no talla', 'models no tallen')} com sempre. "
                f"El més clar: {desajust[0]['text']}")
    elif n["com_sempre"]:
        text = f"Els {base.plural(n['com_sempre'], 'model', 'models')} amb prou dades tallen com sempre."
    else:
        text = (f"Encara no hi ha cap model amb {MIN_DECISIVES} sessions decisives (dues talles provades i "
                "una de comprada).")
    return {"periode": base.periode(f), "minim_decisives": MIN_DECISIVES, "llindar": LLINDAR,
            "resum": {"petit": n["petit"], "gran": n["gran"], "com_sempre": n["com_sempre"],
                      "sense_dades": n[None]},
            "models": models, "text": text}


def _sessions_model(con: sqlite3.Connection, f: Filtre, model: str) -> list:
    """Com `sessions._sessions`, però només amb les proves d'un model (la fitxa NFC ho crida a cada toc)."""
    sess: dict[int, _Sessio] = {}
    for p in con.execute(
            """SELECT p.epc, p.sessio_id, s.inici, s.fi, k.model, k.color, k.talla, (a.venda_id IS NOT NULL) AS venuda
               FROM catalog_sku k JOIN prova p ON p.gtin = k.gtin
               JOIN sessio s ON s.id = p.sessio_id JOIN cabina c ON c.id = s.cabina_id
               LEFT JOIN atribucio a ON a.prova_id = p.id
               WHERE k.model = :m AND p.confianca IN ('alta', 'mitjana')
                 AND s.inici >= :des AND s.inici < :fins AND (:b IS NULL OR c.botiga_id = :b)""",
            base.params(f) | {"m": model}):
        x = sess.get(p["sessio_id"])
        if x is None:
            x = sess[p["sessio_id"]] = _Sessio(p["sessio_id"], p["inici"], p["fi"])
        if p["epc"] not in x.epcs:
            x.epcs.add(p["epc"])
            x.venudes += p["venuda"]
        x.models[model] = x.models.get(model, False) or bool(p["venuda"])
        talles = x.per_variant[(model, p["color"])]
        talles[p["talla"]] = talles.get(p["talla"], False) or bool(p["venuda"])
    return list(sess.values())


def ajust_model(con: sqlite3.Connection, model: str, des: date, fins: date, botiga_id: str | None = None) -> dict | None:
    """Ajust d'un sol model (per a la fitxa NFC i la fitxa del model del tauler). None si no hi ha veredicte."""
    f = Filtre(botiga_id, des, fins)
    sess = _sessions_model(con, f, model)
    r = _comptes(sess, [d for d in _dubtes(sess) if d[1] == model]).get(model)
    if not r:
        return None
    v = veredicte(r["decisives"], r["una_mes"], r["una_menys"])
    if v is None:
        return None
    return {"veredicte": v, "decisives": r["decisives"],
            "pct": base.frac(r["una_mes"] if v == "petit" else r["una_menys"] if v == "gran"
                             else max(r["decisives"] - r["una_mes"] - r["una_menys"], 0), r["decisives"])}


def ajust_fitxa(con: sqlite3.Connection, model: str, idioma: str, avui: date) -> dict | None:
    """Text curt per a la fitxa NFC: {"veredicte", "text", "nota"} o None si no hi ha prou dades."""
    r = ajust_model(con, model, avui - timedelta(days=DIES_FITXA), avui)
    if r is None:
        return None
    return {"veredicte": r["veredicte"],
            "text": TEXT_FITXA[r["veredicte"]].get(idioma, TEXT_FITXA[r["veredicte"]]["ca"]),
            "nota": NOTA_FITXA.get(idioma, NOTA_FITXA["ca"]).replace("{n}", str(r["decisives"]))}
