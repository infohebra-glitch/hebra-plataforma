"""Exportació en Excel de les marques sense botiga (v0.10).

Un llibre ben presentat, en català, per obrir directament amb Excel, Numbers o Google Sheets:
portada amb les xifres clau, comparativa de marques, històric per mes, dissenys, canals,
clients (codi anònim) i l'activitat completa. Les dades de clients van pseudonimitzades
i el text lliure (cims, reparacions, regals) no hi surt mai.
"""

from __future__ import annotations

import hashlib
import io
import sqlite3
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import marques

BLAU = "14457D"
GRANA = "8C304B"
GRIS = "6B6866"
ZEBRA = "F3F5F8"
LINIA = "D9DEE5"

ETIQUETA_EVENT = {
    "toc": "Toc a l'etiqueta", "bloc": "Ha obert una part", "vot": "Vot", "foto": "Foto proposada",
    "regal_escrit": "Missatge de regal escrit", "regal_vist": "Missatge de regal vist", "perfil": "Perfil omplert",
    "cim": "Entrada al quadern", "reparacio": "Demana reparació", "activa": "Peça activada", "venda": "Peça venuda",
    "recorda": "Vol que la recordin",
}
FRANJA = {"no": "Prefereix no dir-ho"}
GENERE = {"dona": "Dona", "home": "Home", "altre": "Altre", "no": "Prefereix no dir-ho"}

_H_FONT = Font(name="Arial", bold=True, color="FFFFFF", size=10)
_H_FILL = PatternFill("solid", fgColor=BLAU)
_COS = Font(name="Arial", size=10, color="1B1A19")
_VORA = Border(bottom=Side(style="thin", color=LINIA))


def _pseud(x: str | None) -> str:
    return hashlib.sha256(x.encode()).hexdigest()[:8].upper() if x else ""


def _data(ts: str | None):
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts[:19])
    except ValueError:
        return None


def _taula(ws, fila: int, capcalera: list[tuple[str, int, str | None]], files: list[list], titol: str | None = None) -> int:
    """Escriu una taula amb capçalera blava, files alternes, formats i filtre. Torna la fila següent lliure.

    capcalera: (títol, amplada, format) on format és None, 'enter', 'dec', 'pct', 'eur', 'data' o 'dia'."""
    if titol:
        ws.cell(fila, 1, titol).font = Font(name="Arial", bold=True, size=12, color=BLAU)
        fila += 1
    for i, (nom, ampl, _) in enumerate(capcalera, 1):
        c = ws.cell(fila, i, nom)
        c.font, c.fill = _H_FONT, _H_FILL
        c.alignment = Alignment(vertical="center", horizontal="left" if i == 1 else "center", wrap_text=True)
        lletra = get_column_letter(i)
        ws.column_dimensions[lletra].width = max(ws.column_dimensions[lletra].width or 0, ampl)
    ws.row_dimensions[fila].height = 30
    primera = fila
    formats = {"enter": "#,##0", "dec": "#,##0.0", "pct": "0%", "eur": '#,##0.00 "€"', "data": "dd/mm/yyyy hh:mm",
               "dia": "dd/mm/yyyy"}
    for n, dades in enumerate(files):
        fila += 1
        for i, v in enumerate(dades, 1):
            c = ws.cell(fila, i, v)
            c.font, c.border = _COS, _VORA
            fmt = capcalera[i - 1][2]
            if fmt:
                c.number_format = formats[fmt]
                c.alignment = Alignment(horizontal="right")
            if n % 2:
                c.fill = PatternFill("solid", fgColor=ZEBRA)
    if files:
        ws.auto_filter.ref = f"A{primera}:{get_column_letter(len(capcalera))}{fila}"
    return fila + 2


def _full(wb: Workbook, nom: str, titol: str, nota: str):
    ws = wb.create_sheet(nom)
    ws.sheet_view.showGridLines = False
    ws["A1"] = titol
    ws["A1"].font = Font(name="Arial", bold=True, size=16, color="1B1A19")
    ws["A2"] = nota
    ws["A2"].font = Font(name="Arial", size=10, color=GRIS, italic=True)
    ws.row_dimensions[1].height = 26
    ws.freeze_panes = "A5"
    return ws


def _pct(v):
    return None if v is None else v / 100


def llibre(con: sqlite3.Connection, marca_ids: list[str] | None = None, amb_prova: bool = False,
           avui: date | None = None) -> bytes:
    """Excel de les marques indicades (o de totes, sense la de prova si no es demana)."""
    avui = avui or date.fromisoformat(marques.ara()[:10])
    if marca_ids is None:
        mqs = con.execute("SELECT * FROM marca WHERE (? OR prova = 0) ORDER BY nom", (int(amb_prova),)).fetchall()
    else:
        mqs = [m for m in (marques.marca(con, i) for i in marca_ids) if m]
    ids = [m["id"] for m in mqs]
    noms = {m["id"]: m["nom"] for m in mqs}
    una = len(mqs) == 1
    resums = {i: marques.resum(con, i, avui) for i in ids}

    wb = Workbook()
    ws = wb.active
    ws.title = "Portada"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 46
    ws.column_dimensions["B"].width = 18
    ws["A1"] = "Hebra"
    ws["A1"].font = Font(name="Arial", bold=True, size=11, color=GRANA)
    ws["A2"] = (noms[ids[0]] if una else "Totes les marques") + " · dades de les etiquetes NFC"
    ws["A2"].font = Font(name="Arial", bold=True, size=20, color="1B1A19")
    ws["A3"] = f"Generat el {datetime.now():%d/%m/%Y a les %H:%M} · últims 6 mesos a l'històric"
    ws["A3"].font = Font(name="Arial", size=10, color=GRIS)
    ws.row_dimensions[2].height = 32
    g = {k: sum(r[k] or 0 for r in resums.values()) for k in
         ("actives", "tocades", "tocs_total", "persones", "amb_perfil", "fotos_aprovades", "venudes")}
    kpis = [
        ("Peces amb NFC activades", g["actives"], "enter"),
        ("Peces tocades alguna vegada", g["tocades"] / g["actives"] if g["actives"] else None, "pct"),
        ("Tocs en total", g["tocs_total"], "enter"),
        ("Tocs per peça tocada", g["tocs_total"] / g["tocades"] if g["tocades"] else None, "dec"),
        ("Clients que es deixen recordar", g["persones"], "enter"),
        ("…dels quals han deixat edat o zona", g["amb_perfil"] / g["persones"] if g["persones"] else None, "pct"),
        ("Fotos de clients publicades", g["fotos_aprovades"], "enter"),
        ("Peces venudes", g["venudes"], "enter"),
    ]
    _taula(ws, 5, [("Xifra", 46, None), ("Valor", 18, "enter")], [[k, v] for k, v, _ in kpis], "Xifres clau")
    for n, (_, _, fmt) in enumerate(kpis):
        ws.cell(7 + n, 2).number_format = {"pct": "0%", "dec": "#,##0.0", "enter": "#,##0"}[fmt]
    f = 7 + len(kpis) + 2
    ws.cell(f, 1, "Com llegir-ho").font = Font(name="Arial", bold=True, size=12, color=BLAU)
    for n, t in enumerate([
        "Cada full té filtres a la capçalera: es pot ordenar i filtrar per marca, mes o disseny.",
        "Persones per mes és una estimació: el client si s'ha deixat recordar i, si no, una per peça.",
        "Els clients surten amb un codi anònim; no hi ha cap nom, correu ni text lliure.",
        "Els tocs de l'equip de cada marca (proves) no es compten.",
        "La marca de prova no hi és tret que s'exporti expressament.",
    ]):
        c = ws.cell(f + 1 + n, 1, "·  " + t)
        c.font = Font(name="Arial", size=10, color="1B1A19")

    if not una:
        w = _full(wb, "Marques", "Comparativa per marca", "Una fila per marca, totes les dades des del primer dia.")
        files = []
        for i in ids:
            r = resums[i]
            canals = marques.per_canal(con, i)
            bl = {b["clau"]: b["pct"] for b in marques.blocs_vistos(con, i)}
            files.append([noms[i], r["actives"], _pct(r["pct_tocades"]), r["tocs_total"], r["tocs_per_peca"],
                          r["mes"]["tocs"], r["persones"], _pct(r["pct_perfil"]), r["fotos_aprovades"], r["venudes"],
                          _pct(bl.get("historia")), canals[0]["canal"] if canals else ""])
        _taula(w, 4, [("Marca", 24, None), ("Peces activades", 12, "enter"), ("% tocades", 11, "pct"),
                      ("Tocs", 10, "enter"), ("Tocs per peça", 11, "dec"), ("Tocs aquest mes", 12, "enter"),
                      ("Clients", 10, "enter"), ("% amb perfil", 11, "pct"), ("Fotos publicades", 12, "enter"),
                      ("Peces venudes", 11, "enter"), ("Llegeixen la història", 13, "pct"),
                      ("Canal que més toca", 20, None)], files)

    w = _full(wb, "Per mes", "Històric per mes", "Tocs, persones, fotos, vendes i peces activades de cada mes.")
    files = []
    for i in ids:
        for h in resums[i]["historic"]:
            files.append([noms[i], h["nom"], h["tocs"], h["persones"], h["fotos"], h["vendes"], h["import"] or None,
                          h["activades"], h["regals"]])
    _taula(w, 4, [("Marca", 22, None), ("Mes", 12, None), ("Tocs", 10, "enter"), ("Persones (estimat)", 13, "enter"),
                  ("Fotos proposades", 12, "enter"), ("Vendes", 10, "enter"), ("Import", 12, "eur"),
                  ("Peces activades", 12, "enter"), ("Regals escrits", 11, "enter")], files)

    w = _full(wb, "Dissenys", "Dissenys que més interessen", "Per a cada disseny: peces, tocs, persones i fotos.")
    files = []
    for i in ids:
        for m in marques.per_model(con, i):
            files.append([noms[i], m["nom"], m["colleccio"] or "", m["unitats"], m["actives"], m["venudes"], m["tocs"],
                          m["tocs"] / m["actives"] if m["actives"] else None, m["persones"], m["fotos"]])
    _taula(w, 4, [("Marca", 22, None), ("Disseny", 28, None), ("Col·lecció", 18, None), ("Unitats", 9, "enter"),
                  ("Activades", 10, "enter"), ("Venudes", 9, "enter"), ("Tocs", 9, "enter"),
                  ("Tocs per peça", 11, "dec"), ("Persones", 10, "enter"), ("Fotos", 9, "enter")], files)

    w = _full(wb, "Canals", "D'on venen i què miren", "Tocs per peça segons on s'ha venut, i parts de la pàgina que s'obren.")
    files = [[noms[i], c["canal"], c["peces"], c["tocs"], c["per_peca"]] for i in ids for c in marques.per_canal(con, i)]
    seg = _taula(w, 4, [("Marca", 22, None), ("Canal", 20, None), ("Peces", 9, "enter"), ("Tocs", 9, "enter"),
                        ("Tocs per peça", 12, "dec")], files, "Per canal de venda")
    files = [[noms[i], b["bloc"], b["n"], _pct(b["pct"])] for i in ids for b in marques.blocs_vistos(con, i)]
    _taula(w, seg, [("Marca", 22, None), ("Part de la pàgina", 30, None), ("Visites que l'obren", 12, "enter"),
                    ("% de visites", 11, "pct")], files, "Què miren")

    w = _full(wb, "Clients", "Clients", "Codi anònim. Fidelitat = fotos × 3 + tocs + peces × 2.")
    files = []
    for i in ids:
        for c in marques.clientes(con, i, limit=100000):
            files.append([noms[i], _pseud(c["id"]), FRANJA.get(c["franja_edat"], c["franja_edat"] or ""),
                          GENERE.get(c["genere"], c["genere"] or ""), c["zona"] or "", c["tocs"], c["peces"], c["fotos"],
                          c["fotos_ok"], c["fidelitat"], _data(c["creada"]), _data(c["darrer"])])
    _taula(w, 4, [("Marca", 22, None), ("Client", 11, None), ("Edat", 12, None), ("Gènere", 12, None),
                  ("Zona", 18, None), ("Tocs", 8, "enter"), ("Peces", 8, "enter"), ("Fotos", 8, "enter"),
                  ("Fotos publicades", 11, "enter"), ("Fidelitat", 10, "enter"), ("Primera visita", 17, "data"),
                  ("Darrera visita", 17, "data")], files)

    w = _full(wb, "Activitat", "Tota l'activitat", "Cada fila és una acció d'una persona amb una peça.")
    files = []
    marc = ",".join("?" * len(ids)) or "''"
    for r in con.execute(f"""
            SELECT e.marca_id, e.ts, e.tipus, e.valor, m.nom model, m.colleccio, p.canal, p.numero, e.token, e.clienta_id
            FROM marca_event e LEFT JOIN marca_peca p ON p.token = e.token
            LEFT JOIN marca_model m ON m.id = p.model_id
            WHERE e.marca_id IN ({marc}) ORDER BY e.ts""", ids):
        valor = r["valor"] if r["tipus"] in ("vot", "bloc") else ""
        if r["tipus"] == "bloc":
            valor = marques.BLOCS.get(valor, valor)
        files.append([noms[r["marca_id"]], _data(r["ts"]), ETIQUETA_EVENT.get(r["tipus"], r["tipus"]), valor,
                      r["model"] or "", r["colleccio"] or "", marques.CANALS.get(r["canal"], r["canal"] or ""),
                      r["numero"], _pseud(r["token"]), _pseud(r["clienta_id"])])
    _taula(w, 4, [("Marca", 20, None), ("Data i hora", 17, "data"), ("Acció", 24, None), ("Detall", 24, None),
                  ("Disseny", 24, None), ("Col·lecció", 16, None), ("Canal", 16, None), ("Núm.", 7, "enter"),
                  ("Peça", 11, None), ("Client", 11, None)], files)

    for full in wb.worksheets:
        full.sheet_properties.tabColor = BLAU
        full.page_setup.orientation = "landscape"
        full.sheet_properties.pageSetUpPr.fitToPage = True
        full.page_setup.fitToWidth = 1
        full.page_setup.fitToHeight = 0
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
