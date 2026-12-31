"""Euros perduts per falta de talla (v0.11): la demanda perduda (insight 7) passada a euros.

Cada petició de talla que no hi era (`base.es_perduda`) val:
    preu de la variant demanada × probabilitat que s'hagués comprat.

La probabilitat és la conversió prova → compra del període, triada de la més concreta a la més general:
  1. la del model, si té >= `MIN_PROVES_MODEL` proves vàlides;
  2. la de la categoria, si té >= `MIN_PROVES_CATEGORIA`;
  3. la de totes les proves del filtre.
Si no hi ha cap prova al període no es pot estimar (eur = None).
El preu és el de la variant demanada; si no en té, el preu mitjà del model al catàleg.

És una estimació prudent: no compta qui no ho ha demanat ni la peça del costat que s'hauria endut.
"""

import sqlite3
from collections import defaultdict
from datetime import timedelta

from . import Filtre, base

MIN_PROVES_MODEL = 10
MIN_PROVES_CATEGORIA = 20


def _eur(x: float) -> str:
    """1340.5 -> «1.341» (punt de milers, sense decimals)."""
    return f"{x:,.0f}".replace(",", ".")


def _conversions(proves) -> tuple[dict, dict, float | None]:
    per_model: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    per_cat: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    n = v = 0
    for p in proves:
        n += 1
        v += p["venuda"]
        if p["model"]:
            per_model[p["model"]][0] += 1
            per_model[p["model"]][1] += p["venuda"]
        if p["categoria"]:
            per_cat[p["categoria"]][0] += 1
            per_cat[p["categoria"]][1] += p["venuda"]
    return per_model, per_cat, (v / n if n else None)


def _preus(con: sqlite3.Connection) -> tuple[dict, dict, dict]:
    per_gtin, cat, suma = {}, {}, defaultdict(list)
    for r in con.execute("SELECT gtin, model, categoria, preu_eur FROM catalog_sku"):
        per_gtin[r["gtin"]] = r["preu_eur"]
        cat[r["model"]] = r["categoria"]
        if r["preu_eur"]:
            suma[r["model"]].append(r["preu_eur"])
    return per_gtin, cat, {m: sum(v) / len(v) for m, v in suma.items()}


def calcula(con: sqlite3.Connection, f: Filtre) -> dict:
    """Totes les peticions perdudes del període amb el seu valor estimat."""
    per_model, per_cat, global_ = _conversions(base.proves_valides(con, f))
    preu_gtin, cat_model, preu_model = _preus(con)
    files = []
    for p in base.peticions(con, f):
        if not base.es_perduda(p):
            continue
        m = p["model"]
        if m and per_model.get(m, [0])[0] >= MIN_PROVES_MODEL:
            n, v = per_model[m]
            conv, font = v / n, "model"
        elif m and per_cat.get(cat_model.get(m), [0])[0] >= MIN_PROVES_CATEGORIA:
            n, v = per_cat[cat_model[m]]
            conv, font = v / n, "categoria"
        else:
            conv, font = global_, "botiga"
        preu = preu_gtin.get(p["gtin_demanat"]) or preu_model.get(m)
        eur = round(preu * conv, 2) if preu is not None and conv is not None else None
        files.append({"peticio": p, "preu": preu, "conversio": conv, "font": font, "eur": eur})
    return {"files": files, "conversio_global": global_}


def eur_per_variant(con: sqlite3.Connection, f: Filtre) -> tuple[dict[str, float], float | None]:
    """({gtin demanat: euros}, total) per afegir-ho a `demanda_perduda` i als informes."""
    c = calcula(con, f)
    per: dict[str, float] = defaultdict(float)
    total, algun = 0.0, False
    for x in c["files"]:
        if x["eur"] is not None:
            per[x["peticio"]["gtin_demanat"]] += x["eur"]
            total += x["eur"]
            algun = True
    return {g: round(v, 2) for g, v in per.items()}, (round(total, 2) if algun else None)


def vendes_perdudes(con: sqlite3.Connection, f: Filtre) -> dict:
    """`GET /vendes-perdudes`: euros perduts per talles que no hi eren, per variant, per model i per setmana."""
    info = base.info_models(con)
    c = calcula(con, f)
    per_variant: dict[str, dict] = {}
    per_model: dict[str, dict] = {}
    setmanes: dict[str, dict] = {}
    for x in c["files"]:
        p = x["peticio"]
        g = p["gtin_demanat"]
        r = per_variant.setdefault(g, {"gtin": g, "model": p["model"], "nom": base.nom_model(info, p["model"]),
                                       "color": p["color"], "talla": p["talla_demanada"], "peticions": 0,
                                       "preu": x["preu"], "conversio": round(x["conversio"], 3)
                                       if x["conversio"] is not None else None, "font": x["font"], "eur": 0.0})
        r["peticions"] += 1
        r["eur"] += x["eur"] or 0
        mm = per_model.setdefault(p["model"] or "", {"model": p["model"], "nom": base.nom_model(info, p["model"]),
                                                    "peticions": 0, "eur": 0.0})
        mm["peticions"] += 1
        mm["eur"] += x["eur"] or 0
        dl = base.dilluns(base.dt(p["hora_peticio"]).date()).isoformat()
        s = setmanes.setdefault(dl, {"setmana": dl, "peticions": 0, "eur": 0.0})
        s["peticions"] += 1
        s["eur"] += x["eur"] or 0
    variants = sorted(per_variant.values(), key=lambda r: (-r["eur"], -r["peticions"], r["gtin"]))
    for r in variants:
        r["eur"] = round(r["eur"], 2)
    models = sorted(per_model.values(), key=lambda r: (-r["eur"], -r["peticions"]))
    for r in models:
        r["eur"] = round(r["eur"], 2)
    # Totes les setmanes del període, també les que no han perdut res (perquè el gràfic no salti).
    serie, d = [], base.dilluns(f.des)
    while d <= f.fins:
        k = d.isoformat()
        s = setmanes.get(k, {"setmana": k, "peticions": 0, "eur": 0.0})
        serie.append({**s, "eur": round(s["eur"], 2)})
        d += timedelta(days=7)
    estimables = [x for x in c["files"] if x["eur"] is not None]
    total = round(sum(x["eur"] for x in estimables), 2) if estimables else None
    n = len(c["files"])
    if not n:
        text = "Cap petició de talla sense estoc al període: no s'ha perdut cap venda per falta de talla."
    elif total is None:
        text = (f"{base.plural(n, 'petició', 'peticions')} de talles que no hi eren, però encara no hi ha proves "
                "ni preus per posar-hi euros.")
    else:
        top = variants[0]
        setm = base.setmanes(f)
        per_setm = f" (uns {_eur(total / setm)} € per setmana)" if setm >= 2 else ""
        text = (f"Has perdut uns {_eur(total)} €{per_setm} per no tenir la talla que et demanaven. "
                f"El que més: «{top['nom']}» en {top['talla']}, {_eur(top['eur'])} € "
                f"({base.plural(top['peticions'], 'petició', 'peticions')}).")
    return {"periode": base.periode(f), "total_eur": total, "peticions": n,
            "per_setmana_eur": round(total / base.setmanes(f), 2) if total is not None and base.setmanes(f) else None,
            "per_variant": variants, "per_model": models, "setmanes": serie, "text": text,
            "metode": ("Preu de la talla demanada × conversió prova → compra del model (o de la categoria, o de "
                       "la botiga si hi ha poques proves). No compta qui no ho demana ni la peça del costat.")}
