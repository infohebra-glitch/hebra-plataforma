"""Pàgines web de les marques sense botiga (v0.9). Vegeu hebra/marques.py i docs/MARQUES-SENSE-BOTIGA.md.

  * /t/{token}          Pàgina de la peça per a la clienta (pública). Si l'etiqueta encara és lliure i
                        qui la toca és de la marca, s'hi activa.
  * /m/entra, /m/surt   Accés de l'equip de la marca (galeta `hebra_marca`, separada del tauler).
  * /m/{marca}/...      Espai de la marca: resum, peces, activar, comunitat, clients, històric, el meu espai.
  * /cervell/...        Totes les marques juntes. Només usuaris admin del tauler (galeta `hebra_sessio`).

Tot és HTML fet al servidor (funciona igual al mòbil i a l'ordinador) amb un sol fitxer JS propi
(/static/marques.js) per a la gravació NFC i els blocs vistos: la CSP no permet scripts en línia.
"""

import secrets
from datetime import date
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from . import auth, benvinguda, exporta_marques, grafics_svg, marques, pagines, temps

router = APIRouter(include_in_schema=False)
plantilles = Jinja2Templates(directory=Path(__file__).parent / "templates")
plantilles.env.globals["CANALS"] = marques.CANALS
plantilles.env.globals["BLOCS"] = marques.BLOCS
plantilles.env.filters["nom_mes"] = marques.nom_mes
plantilles.env.filters["codi"] = marques.codi_clienta


def _num(v, unitat: str = "enter") -> str:
    """Xifra en format català (1.234 · 3,4 · 25 €)."""
    if v is None:
        return "–"
    return grafics_svg.format_valor(v, unitat)


plantilles.env.filters["num"] = _num
MAX_FOTO = 8 * 1024 * 1024
DURADA_CLIENTA_S = 2 * 365 * 24 * 3600


def _con(request: Request):
    return request.app.state.con


def _cfg(request: Request):
    return request.app.state.cfg


def _ip(request: Request) -> str:
    return request.client.host if request.client else "?"


def _limit(request: Request) -> None:
    if not request.app.state.limit_fitxa.permet(_ip(request)):
        raise HTTPException(429, "Massa peticions. Espera un moment.")


# ---------------------------------------------------------------- Qui és qui


def admin_de_galeta(request: Request) -> dict | None:
    testimoni = request.cookies.get(auth.NOM_GALETA, "")
    dades = auth.llegeix(_cfg(request).secret, testimoni) if testimoni else None
    fila = auth.usuari_per_id(_con(request), dades[0]) if dades else None
    if fila is None or fila["versio_sessio"] != dades[1] or fila["rol"] != "admin":
        return None
    return auth.usuari_json(fila)


def usuari_marca(request: Request):
    return marques.usuari_de_galeta(_con(request), _cfg(request).secret, request.cookies.get(marques.NOM_GALETA_MARCA))


def acces(request: Request, marca_id: str) -> dict:
    """L'equip de la marca només entra al seu espai; un admin de Hebra entra a tots."""
    mq = marques.marca(_con(request), marca_id)
    if mq is None:
        raise HTTPException(404, "Espai desconegut")
    u = usuari_marca(request)
    if u is not None and u["marca_id"] == marca_id:
        return {"marca": mq, "nom": u["nom"], "admin": False}
    a = admin_de_galeta(request)
    if a is not None:
        return {"marca": mq, "nom": a["nom"], "admin": True}
    raise HTTPException(303, headers={"Location": f"/m/entra?seg={quote('/m/' + marca_id + '/')}"})


def nomes_admin(request: Request) -> dict:
    a = admin_de_galeta(request)
    if a is None:
        raise HTTPException(303, headers={"Location": "/cervell/entra"})
    return a


def _pagina(request: Request, plantilla: str, ctx: dict, seccio: str = "") -> HTMLResponse:
    mq = ctx.get("marca")
    if mq is not None and "c" not in ctx:
        ctx["c"] = marques.config(_con(request), mq["id"])
    ctx.setdefault("seccio", seccio)
    ctx.setdefault("missatge", request.query_params.get("ok"))
    ctx.setdefault("error", request.query_params.get("error"))
    return plantilles.TemplateResponse(request, plantilla, ctx)


def _torna(url: str, ok: str | None = None, error: str | None = None) -> RedirectResponse:
    sep = "&" if "?" in url else "?"
    if ok:
        url += f"{sep}ok={quote(ok)}"
    elif error:
        url += f"{sep}error={quote(error)}"
    return RedirectResponse(url, status_code=303)


# ---------------------------------------------------------------- Accés de l'equip de la marca


@router.get("/m/entra", response_class=HTMLResponse)
def entra_form(request: Request, seg: str = "/m/"):
    return _pagina(request, "marca_entra.html", {"seg": seg if seg.startswith("/m/") else "/m/"})


@router.post("/m/entra")
def entra(request: Request, correu: str = Form(...), contrasenya: str = Form(...), seg: str = Form("/m/")):
    ip = _ip(request)
    limit = request.app.state.limit_sessio
    if limit.bloquejat(ip):
        return _torna("/m/entra", error="Massa intents. Torna-ho a provar d'aquí a una estona.")
    u = marques.autentica(_con(request), correu, contrasenya)
    if u is None:
        limit.falla(ip)
        return _torna("/m/entra", error="Correu o contrasenya incorrectes")
    resp = RedirectResponse(seg if seg.startswith("/m/") and seg != "/m/" else f"/m/{u['marca_id']}/", status_code=303)
    resp.set_cookie(marques.NOM_GALETA_MARCA,
                    auth.signa(marques.secret_marca(_cfg(request).secret), u["id"], durada_s=30 * 24 * 3600,
                               versio=u["versio_sessio"]),
                    max_age=30 * 24 * 3600, httponly=True, samesite="lax", secure=_cfg(request).galeta_segura, path="/")
    return resp


@router.post("/m/surt")
def surt():
    resp = RedirectResponse("/m/entra", status_code=303)
    resp.delete_cookie(marques.NOM_GALETA_MARCA, path="/")
    return resp


@router.get("/m/")
def m_arrel(request: Request):
    u = usuari_marca(request)
    if u is not None:
        return RedirectResponse(f"/m/{u['marca_id']}/", status_code=303)
    if admin_de_galeta(request):
        return RedirectResponse("/cervell/", status_code=303)
    return RedirectResponse("/m/entra", status_code=303)


# ---------------------------------------------------------------- Gràfics


# A l'espai de cada marca, la primera sèrie va amb el color de la marca i la segona en gris càlid
# (abans eren el blau i el taronja per defecte, fora de cap paleta).
_GRIS = "#9E9997"


def _series(series, color):
    return [{"nom": n, "valors": v, **({"color": c} if (c := (color if i == 0 else _GRIS if i == 1 else None)) else {})}
            for i, (n, v) in enumerate(series)]


def _grafic_linia(titol, eix, series, unitat="enter", amplada=640, alcada=230, color=None):
    return grafics_svg.linia({"titol": titol, "unitat": unitat, "eix_x": eix, "series": _series(series, color)},
                             amplada, alcada)


def _grafic_barres(titol, eix, series, unitat="enter", amplada=640, alcada=230, color=None):
    return grafics_svg.barres({"titol": titol, "unitat": unitat, "eix_x": eix, "series": _series(series, color)},
                              amplada, alcada)


# ---------------------------------------------------------------- Espai de la marca


@router.get("/m/{marca_id}/", response_class=HTMLResponse)
def m_resum(request: Request, marca_id: str):
    a = acces(request, marca_id)
    con = _con(request)
    r = marques.resum(con, marca_id)
    h = r["historic"]
    eix = [x["nom"] for x in h]
    color = marques.config(con, marca_id)["colors"]["principal"]
    guia = marques.primers_passos(con, marca_id)
    return _pagina(request, "marca_resum.html", {
        **a, "r": r, "rec": marques.recomanacions(con, marca_id, r), "models": marques.per_model(con, marca_id)[:6],
        "canals": marques.per_canal(con, marca_id), "blocs": marques.blocs_vistos(con, marca_id), "guia": guia,
        # Sense cap toc ni venda a l'històric, els gràfics serien línies planes a zero: no es mostren.
        "amb_historic": any(x["tocs"] or x["vendes"] for x in h),
        "g_tocs": _grafic_linia("Tocs i persones per mes", eix, [("Tocs", [x["tocs"] for x in h]),
                                                                 ("Persones", [x["persones"] for x in h])], color=color),
        "g_vendes": _grafic_barres("Peces venudes per mes", eix, [("Venudes", [x["vendes"] for x in h])], color=color),
    }, "resum")


@router.get("/m/{marca_id}/historic", response_class=HTMLResponse)
def m_historic(request: Request, marca_id: str, mesos: int = 12):
    a = acces(request, marca_id)
    con = _con(request)
    mesos = max(3, min(mesos, 24))
    avui = date.fromisoformat(temps.ara()[:10])
    ms = marques.mesos(avui, mesos)
    r = marques.resum(con, marca_id, avui)
    # resum() dona 6 mesos; per a l'històric llarg el recalculem amb tots els mesos demanats.
    h = _historic_llarg(con, marca_id, ms)
    eix = [x["nom"] for x in h]
    color = marques.config(con, marca_id)["colors"]["principal"]
    return _pagina(request, "marca_historic.html", {
        **a, "r": r, "h": h, "mesos": mesos, "fidels": marques.fidels_per_mes(con, marca_id, ms), "ms": ms,
        "g_tocs": _grafic_linia("Tocs per mes", eix, [("Tocs", [x["tocs"] for x in h]), ("Persones", [x["persones"] for x in h])],
                                color=color),
        "g_fotos": _grafic_barres("Fotos proposades per mes", eix, [("Fotos", [x["fotos"] for x in h])], color=color),
        "g_vendes": _grafic_barres("Vendes per mes", eix, [("Venudes", [x["vendes"] for x in h]),
                                                           ("Activades", [x["activades"] for x in h])], color=color),
    }, "historic")


def _historic_llarg(con, marca_id: str, ms: list[str]) -> list[dict]:
    per = {m: {"tocs": 0, "persones": set(), "fotos": 0, "vendes": 0, "import": 0.0, "activades": 0, "regals": 0,
               "vots": 0} for m in ms}
    for e in con.execute("SELECT tipus, token, clienta_id, ts FROM marca_event WHERE marca_id = ? AND ts >= ?",
                         (marca_id, ms[0] + "-01")):
        d = per.get(e["ts"][:7])
        if d is None:
            continue
        if e["tipus"] == "toc":
            d["tocs"] += 1
            d["persones"].add(e["clienta_id"] or "p:" + (e["token"] or ""))
        elif e["tipus"] in ("foto", "activa", "vot"):
            d[{"foto": "fotos", "activa": "activades", "vot": "vots"}[e["tipus"]]] += 1
        elif e["tipus"] == "regal_escrit":
            d["regals"] += 1
    for p in con.execute("SELECT venuda, preu_eur FROM marca_peca WHERE marca_id = ? AND estat = 'venuda' AND venuda >= ?",
                         (marca_id, ms[0] + "-01")):
        d = per.get(p["venuda"][:7])
        if d:
            d["vendes"] += 1
            d["import"] += p["preu_eur"] or 0
    return [{"mes": m, "nom": marques.nom_mes(m), **{k: (len(v) if k == "persones" else v) for k, v in d.items()}}
            for m, d in per.items()]


@router.get("/m/{marca_id}/peces", response_class=HTMLResponse)
def m_peces(request: Request, marca_id: str, estat: str = "", model: str = "", editar: str = ""):
    a = acces(request, marca_id)
    con = _con(request)
    params, where = [marca_id], ["p.marca_id = ?", "p.estat != 'lliure'"]
    if estat in ("activa", "venuda", "baixa"):
        where.append("p.estat = ?")
        params.append(estat)
    if model.isdigit():
        where.append("p.model_id = ?")
        params.append(int(model))
    peces = con.execute(f"""SELECT p.*, m.nom model_nom, m.unitats,
                              (SELECT COUNT(*) FROM marca_event e WHERE e.token = p.token AND e.tipus = 'toc') tocs,
                              (SELECT MAX(ts) FROM marca_event e WHERE e.token = p.token AND e.tipus = 'toc') darrer
                           FROM marca_peca p LEFT JOIN marca_model m ON m.id = p.model_id
                           WHERE {' AND '.join(where)} ORDER BY p.activada DESC LIMIT 300""", params).fetchall()
    lliures = con.execute("SELECT COUNT(*) FROM marca_peca WHERE marca_id = ? AND estat = 'lliure'", (marca_id,)).fetchone()[0]
    edit = marques.model(con, marca_id, editar) if editar else None
    import json
    return _pagina(request, "marca_peces.html", {
        **a, "models": marques.per_model(con, marca_id), "peces": peces, "estat": estat, "model_sel": model,
        "lliures": lliures, "edit": edit, "edit_camps": json.loads(edit["camps_json"]) if edit else {},
    }, "peces")


@router.post("/m/{marca_id}/models")
async def m_desa_model(request: Request, marca_id: str):
    acces(request, marca_id)
    form = await request.form()
    con = _con(request)
    cfg = marques.config(con, marca_id)
    try:
        unitats = int(form.get("unitats")) if (form.get("unitats") or "").strip() else None
        mid = marques.desa_model(con, marca_id, form.get("nom", ""), form.get("colleccio", ""), unitats,
                                 form.get("historia", ""), form.get("composicio", ""),
                                 {c["id"]: form.get("camp_" + c["id"], "") for c in cfg["camps"]},
                                 int(form["id"]) if (form.get("id") or "").isdigit() else None)
        foto = form.get("foto")
        if foto is not None and getattr(foto, "filename", ""):
            dades = await foto.read(MAX_FOTO + 1)
            if dades:
                iid = marques.desa_imatge_marca(con, marca_id, "model", dades)
                con.execute("UPDATE marca_model SET imatge_id = ? WHERE id = ?", (iid, mid))
                con.commit()
    except ValueError as e:
        return _torna(f"/m/{marca_id}/peces", error=str(e))
    return _torna(f"/m/{marca_id}/peces", ok="Model desat")


@router.post("/m/{marca_id}/models/{model_id}/baixa")
def m_baixa_model(request: Request, marca_id: str, model_id: int):
    acces(request, marca_id)
    _con(request).execute("UPDATE marca_model SET actiu = 0 WHERE id = ? AND marca_id = ?", (model_id, marca_id))
    _con(request).commit()
    return _torna(f"/m/{marca_id}/peces", ok="Model amagat")


@router.post("/m/{marca_id}/peces/{token}/venuda")
def m_venuda(request: Request, marca_id: str, token: str, preu: str = Form(""), canal: str = Form("")):
    acces(request, marca_id)
    try:
        p = float(preu.replace(",", ".")) if preu.strip() else None
        marques.marca_venuda(_con(request), marca_id, token, p, canal or None)
    except ValueError as e:
        return _torna(f"/m/{marca_id}/peces", error=str(e))
    return _torna(f"/m/{marca_id}/peces", ok="Peça marcada com a venuda")


@router.post("/m/{marca_id}/peces/{token}/baixa")
def m_baixa_peca(request: Request, marca_id: str, token: str):
    acces(request, marca_id)
    _con(request).execute("UPDATE marca_peca SET estat = 'baixa' WHERE token = ? AND marca_id = ?", (token, marca_id))
    _con(request).commit()
    return _torna(f"/m/{marca_id}/peces", ok="Peça donada de baixa")


@router.get("/m/{marca_id}/activar", response_class=HTMLResponse)
def m_activar(request: Request, marca_id: str, mode: str = "buides", fet: str = ""):
    a = acces(request, marca_id)
    con = _con(request)
    mods = marques.models(con, marca_id)
    nova = marques.peca(con, fet) if fet else None
    if nova is not None and nova["marca_id"] != marca_id:
        nova = None
    base = str(request.base_url).rstrip("/")
    return _pagina(request, "marca_activar.html", {
        **a, "models": mods, "mode": "gravades" if mode == "gravades" else "buides", "nova": nova,
        "url_nova": f"{base}/t/{nova['token']}" if nova else None,
        "seguents": {m["id"]: marques.seguent_numero(con, marca_id, m["id"]) for m in mods},
    }, "activar")


@router.post("/m/{marca_id}/activar")
def m_activa_buida(request: Request, marca_id: str, model_id: str = Form(...), numero: str = Form(""),
                   canal: str = Form(""), lloc: str = Form("")):
    """Etiqueta buida, sota demanda: es crea l'enllaç únic i el mòbil el grava (Web NFC o una app)."""
    acces(request, marca_id)
    con = _con(request)
    try:
        if marques.model(con, marca_id, model_id) is None:
            raise ValueError("Tria un model (o crea'n un a «Peces»)")
        token = marques.nova_peca(con, marca_id, "demanda")
        try:
            marques.activa(con, marca_id, token, int(model_id), int(numero) if numero.strip() else None, canal or None, lloc)
        except ValueError:
            con.execute("DELETE FROM marca_peca WHERE token = ?", (token,))
            con.commit()
            raise
    except ValueError as e:
        return _torna(f"/m/{marca_id}/activar", error=str(e))
    return RedirectResponse(f"/m/{marca_id}/activar?fet={token}", status_code=303)


@router.post("/m/{marca_id}/lot")
def m_lot(request: Request, marca_id: str, n: int = Form(...)):
    """Lot d'enllaços per gravar a fàbrica (etiquetes ja gravades). Es baixa en CSV."""
    acces(request, marca_id)
    try:
        tokens = marques.genera_lot(_con(request), marca_id, n)
    except ValueError as e:
        return _torna(f"/m/{marca_id}/activar?mode=gravades", error=str(e))
    base = str(request.base_url).rstrip("/")
    csv = "numero,url\n" + "".join(f"{i + 1},{base}/t/{t}\n" for i, t in enumerate(tokens))
    return Response(csv, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="hebra-{marca_id}-etiquetes-{len(tokens)}.csv"'})


@router.get("/m/{marca_id}/comunitat", response_class=HTMLResponse)
def m_comunitat(request: Request, marca_id: str):
    a = acces(request, marca_id)
    con = _con(request)
    fotos = {e: con.execute("""SELECT i.id, i.text, i.ts, i.clienta_id, i.estat, m.nom model FROM marca_imatge i
                                LEFT JOIN marca_peca p ON p.token = i.token LEFT JOIN marca_model m ON m.id = p.model_id
                                WHERE i.marca_id = ? AND i.tipus = 'clienta' AND i.estat = ? ORDER BY i.id DESC LIMIT 60""",
                             (marca_id, e)).fetchall() for e in ("pendent", "aprovada")}
    entrades = con.execute("""SELECT e.*, m.nom model, p.numero FROM marca_entrada e LEFT JOIN marca_peca p ON p.token = e.token
                              LEFT JOIN marca_model m ON m.id = p.model_id WHERE e.marca_id = ? ORDER BY e.ts DESC LIMIT 50""",
                           (marca_id,)).fetchall()
    return _pagina(request, "marca_comunitat.html", {**a, "fotos": fotos, "vots": marques.votacio(con, marca_id),
                                                     "entrades": entrades}, "comunitat")


@router.post("/m/{marca_id}/fotos/{foto_id}")
def m_revisa_foto(request: Request, marca_id: str, foto_id: int, estat: str = Form(...)):
    acces(request, marca_id)
    try:
        marques.revisa_foto(_con(request), marca_id, foto_id, estat)
    except ValueError as e:
        return _torna(f"/m/{marca_id}/comunitat", error=str(e))
    return _torna(f"/m/{marca_id}/comunitat", ok="Foto aprovada" if estat == "aprovada" else "Foto rebutjada")


@router.post("/m/{marca_id}/entrades/{eid}")
def m_tanca_entrada(request: Request, marca_id: str, eid: int):
    acces(request, marca_id)
    _con(request).execute("UPDATE marca_entrada SET estat = 'feta' WHERE id = ? AND marca_id = ?", (eid, marca_id))
    _con(request).commit()
    return _torna(f"/m/{marca_id}/comunitat", ok="Marcada com a feta")


@router.get("/m/{marca_id}/clientes")
def m_clientes_antic(marca_id: str):
    return RedirectResponse(f"/m/{marca_id}/clients", status_code=301)


@router.get("/m/{marca_id}/clients", response_class=HTMLResponse)
def m_clientes(request: Request, marca_id: str):
    a = acces(request, marca_id)
    con = _con(request)
    llista = marques.clientes(con, marca_id)
    ids = [marca_id]
    return _pagina(request, "marca_clientes.html", {**a, "clientes": llista, "perfils": marques.perfils_globals(con, ids),
                                                    "r": marques.resum(con, marca_id)}, "clients")


@router.get("/m/{marca_id}/clients/{cid}", response_class=HTMLResponse)
def m_clienta(request: Request, marca_id: str, cid: str):
    a = acces(request, marca_id)
    p = marques.perfil_clienta(_con(request), marca_id, cid)
    if p is None:
        raise HTTPException(404, "Client desconegut")
    return _pagina(request, "marca_clienta.html", {**a, "pf": p}, "clients")


@router.get("/m/{marca_id}/espai", response_class=HTMLResponse)
def m_espai(request: Request, marca_id: str):
    a = acces(request, marca_id)
    con = _con(request)
    exemple = con.execute("SELECT token FROM marca_peca WHERE marca_id = ? AND estat != 'lliure' ORDER BY activada DESC LIMIT 1",
                          (marca_id,)).fetchone()
    return _pagina(request, "marca_espai.html", {**a, "exemple": exemple["token"] if exemple else None,
                                                 "idiomes": marques.IDIOMES}, "espai")


@router.post("/m/{marca_id}/espai")
async def m_desa_espai(request: Request, marca_id: str):
    acces(request, marca_id)
    con = _con(request)
    f = await request.form()
    linies = lambda k: [x for x in (f.get(k) or "").splitlines() if x.strip()]  # noqa: E731
    canvis = {
        "colors": {k: f.get("color_" + k) for k in ("principal", "fons", "text")},
        "eslogan": f.get("eslogan", ""), "historia": f.get("historia", ""), "instagram": f.get("instagram", ""),
        "blocs": {b: f.get("bloc_" + b) == "1" for b in marques.BLOCS},
        "idiomes": f.getlist("idiomes"), "camps": linies("camps"), "punts_venda": linies("punts_venda"),
        "votacio": {"pregunta": f.get("vot_pregunta", ""), "opcions": linies("vot_opcions")},
    }
    try:
        logo = f.get("logo")
        if logo is not None and getattr(logo, "filename", ""):
            dades = await logo.read(MAX_FOTO + 1)
            if dades:
                canvis["logo_id"] = marques.desa_imatge_marca(con, marca_id, "logo", dades)
        marques.desa_config(con, marca_id, canvis)
    except ValueError as e:
        return _torna(f"/m/{marca_id}/espai", error=str(e))
    return _torna(f"/m/{marca_id}/espai", ok="Canvis desats")


@router.get("/m/img/{iid}")
def m_imatge(request: Request, iid: int, marca_id: str | None = None):
    """Fotos públiques: logos, models i fotos de clientes ja aprovades. Les pendents només les veu la marca."""
    con = _con(request)
    fila = con.execute("SELECT * FROM marca_imatge WHERE id = ?", (iid,)).fetchone()
    if fila is None:
        raise HTTPException(404, "Imatge no trobada")
    if fila["estat"] != "aprovada":
        u = usuari_marca(request)
        if not ((u is not None and u["marca_id"] == fila["marca_id"]) or admin_de_galeta(request)):
            raise HTTPException(404, "Imatge no trobada")
        return Response(fila["dades"], media_type=fila["mime"], headers={"Cache-Control": "private, no-store"})
    return Response(fila["dades"], media_type=fila["mime"], headers={"Cache-Control": "public, max-age=86400"})


# ---------------------------------------------------------------- Pàgines de cada disseny (v0.10)


async def _fitxers(form, camp: str = "fitxers") -> list[tuple[str, bytes]]:
    res = []
    for f in form.getlist(camp):
        if getattr(f, "filename", ""):
            dades = await f.read(pagines.MAX_FITXER + 1)
            if dades:
                res.append((f.filename, dades))
    return res


@router.get("/m/{marca_id}/pagines", response_class=HTMLResponse)
def m_pagines(request: Request, marca_id: str):
    a = acces(request, marca_id)
    con = _con(request)
    return _pagina(request, "marca_pagines.html", {**a, "dissenys": pagines.estat_per_disseny(con, marca_id),
                                                   "encarrecs": pagines.encarrecs(con, marca_id)}, "pagines")


@router.get("/m/{marca_id}/pagines/{model_id}", response_class=HTMLResponse)
def m_pagina_disseny(request: Request, marca_id: str, model_id: int):
    a = acces(request, marca_id)
    con = _con(request)
    m = marques.model(con, marca_id, model_id)
    if m is None:
        raise HTTPException(404, "Disseny desconegut")
    peces = con.execute("""SELECT token, numero FROM marca_peca WHERE marca_id = ? AND model_id = ?
                           AND estat IN ('activa', 'venuda') ORDER BY numero""", (marca_id, model_id)).fetchall()
    lnd = pagines.landing(con, marca_id, model_id)
    propies = con.execute("""SELECT l.*, p.numero FROM marca_landing l JOIN marca_peca p ON p.token = l.token
                             WHERE l.model_id = ? AND l.token IS NOT NULL ORDER BY p.numero""", (model_id,)).fetchall()
    exemple = peces[0]["token"] if peces else None
    return _pagina(request, "marca_pagina_disseny.html", {
        **a, "m": m, "peces": peces, "landing": lnd, "propies": propies, "exemple": exemple,
        "encarrecs": [pagines.encarrec(con, e["id"]) for e in pagines.encarrecs(con, marca_id, model_id)],
        "max_mb": pagines.MAX_FITXER // (1024 * 1024), "max_fitxers": pagines.MAX_FITXERS}, "pagines")


@router.post("/m/{marca_id}/pagines/{model_id}/envia")
async def m_envia_material(request: Request, marca_id: str, model_id: int):
    acces(request, marca_id)
    f = await request.form()
    try:
        fitxers = await _fitxers(f)
        pagines.nou_encarrec(_con(request), marca_id, model_id, f.get("text", ""), f.get("enllacos", ""),
                             f.get("token") or None, fitxers)
    except pagines.ErrorPagina as e:
        return _torna(f"/m/{marca_id}/pagines/{model_id}", error=str(e))
    return _torna(f"/m/{marca_id}/pagines/{model_id}",
                  ok="Rebut! L'equip de Hebra prepara la pàgina i te l'ensenyarem aquí mateix.")


@router.post("/m/{marca_id}/encarrecs/{eid}/afegeix")
async def m_afegeix_material(request: Request, marca_id: str, eid: int):
    acces(request, marca_id)
    f = await request.form()
    e = pagines.encarrec(_con(request), eid, marca_id)
    if e is None:
        raise HTTPException(404, "Enviament desconegut")
    try:
        n = pagines.afegeix_material(_con(request), marca_id, eid, await _fitxers(f))
    except pagines.ErrorPagina as err:
        return _torna(f"/m/{marca_id}/pagines/{e['model_id']}", error=str(err))
    return _torna(f"/m/{marca_id}/pagines/{e['model_id']}", ok=f"{n} fitxers afegits")


@router.get("/m/material/{mid}")
def m_material(request: Request, mid: int, veure: int = 0):
    """El material que envia la marca només el veuen la marca i Hebra."""
    con = _con(request)
    mt = pagines.material(con, mid)
    if mt is None:
        raise HTTPException(404, "Fitxer no trobat")
    u = usuari_marca(request)
    if not ((u is not None and u["marca_id"] == mt["marca_id"]) or admin_de_galeta(request)):
        raise HTTPException(404, "Fitxer no trobat")
    inline = veure and mt["mime"] in pagines.IMATGE_VISIBLE
    disp = "inline" if inline else f"attachment; filename*=UTF-8''{quote(mt['nom'])}"
    return Response(mt["dades"], media_type=mt["mime"] if inline else "application/octet-stream",
                    headers={"Content-Disposition": disp, "Cache-Control": "private, no-store"})


@router.get("/m/li/{iid}")
def m_imatge_landing(request: Request, iid: int):
    fila = pagines.imatge(_con(request), iid)
    if fila is None:
        raise HTTPException(404, "Imatge no trobada")
    return Response(fila["dades"], media_type=fila["mime"], headers={"Cache-Control": "public, max-age=86400"})


@router.get("/m/{marca_id}/pagines/{model_id}/veure", response_class=HTMLResponse)
def m_previsualitza(request: Request, marca_id: str, model_id: int, token: str | None = None):
    """Com queda la pàgina (també l'esborrany), amb els colors de la marca."""
    a = acces(request, marca_id)
    con = _con(request)
    m = marques.model(con, marca_id, model_id)
    if m is None:
        raise HTTPException(404, "Disseny desconegut")
    lnd = pagines.landing(con, marca_id, model_id, token)
    if lnd is None:
        raise HTTPException(404, "Encara no hi ha pàgina")
    return _pagina(request, "pagina_vista.html", {**a, "m": m, "landing": lnd})


def _cervell_ctx(request: Request, a: dict) -> dict:
    con = _con(request)
    return {"admin": a, "totes": con.execute("SELECT id, nom, prova FROM marca ORDER BY nom").fetchall(),
            "per_fer": con.execute("SELECT COUNT(*) FROM marca_encarrec WHERE estat IN ('rebut', 'preparant')").fetchone()[0]}


@router.get("/cervell/pagines", response_class=HTMLResponse)
def cervell_pagines(request: Request, tots: int = 0):
    a = nomes_admin(request)
    con = _con(request)
    llista = pagines.encarrecs(con, estats=None if tots else ("rebut", "preparant"))
    return _pagina(request, "cervell_pagines.html", {**_cervell_ctx(request, a), "encarrecs": llista, "tots": tots})


@router.get("/cervell/pagines/{eid}", response_class=HTMLResponse)
def cervell_encarrec(request: Request, eid: int):
    a = nomes_admin(request)
    con = _con(request)
    e = pagines.encarrec(con, eid)
    if e is None:
        raise HTTPException(404, "Encàrrec desconegut")
    lnd = pagines.landing(con, e["marca_id"], e["model_id"], e["token"]) if e["model_id"] else None
    if lnd is None and e["model_id"] and not e["token"]:
        lnd = None
    seccions = (lnd["seccions"] if lnd else []) + [{}] * (pagines.MAX_SECCIONS - len(lnd["seccions"] if lnd else []))
    altres = [x for x in pagines.encarrecs(con, e["marca_id"], e["model_id"]) if x["id"] != eid]
    return _pagina(request, "cervell_encarrec.html", {
        **_cervell_ctx(request, a), "e": e, "landing": lnd, "seccions": seccions[:pagines.MAX_SECCIONS],
        "altres": altres, "c_marca": marques.config(con, e["marca_id"]), "estats": pagines.ESTATS,
        "fotos_material": [mt for mt in e["materials"] if mt["mime"].startswith("image/")]})


@router.post("/cervell/pagines/{eid}/estat")
def cervell_estat_encarrec(request: Request, eid: int, estat: str = Form(...), nota: str = Form("")):
    nomes_admin(request)
    try:
        pagines.canvia_estat(_con(request), eid, estat, nota)
    except pagines.ErrorPagina as e:
        return _torna(f"/cervell/pagines/{eid}", error=str(e))
    return _torna(f"/cervell/pagines/{eid}", ok="Estat desat")


@router.post("/cervell/pagines/{eid}/pagina")
async def cervell_desa_pagina(request: Request, eid: int):
    """Desa (o publica) la pàgina d'aquest encàrrec: textos, portada, seccions i galeria."""
    nomes_admin(request)
    con = _con(request)
    e = pagines.encarrec(con, eid)
    if e is None or not e["model_id"]:
        raise HTTPException(404, "Encàrrec desconegut")
    f = await request.form()
    mq = e["marca_id"]

    async def una_foto(camp_fitxer: str, camp_material: str, camp_actual: str | None):
        fitxer = f.get(camp_fitxer)
        if fitxer is not None and getattr(fitxer, "filename", ""):
            dades = await fitxer.read(pagines.MAX_FITXER + 1)
            if dades:
                return pagines.desa_imatge(con, mq, dades)
        if f.get(camp_material):
            return pagines.imatge_de_material(con, mq, int(f.get(camp_material)))
        if camp_actual and f.get(camp_actual) and not f.get(camp_actual + "_treu"):
            return int(f.get(camp_actual))
        return None

    try:
        portada = await una_foto("portada", "portada_material", "portada_id")
        seccions = []
        for i in range(pagines.MAX_SECCIONS):
            seccions.append({"titol": f.get(f"s{i}_titol", ""), "text": f.get(f"s{i}_text", ""),
                             "imatge_id": await una_foto(f"s{i}_imatge", f"s{i}_material", f"s{i}_imatge_id")})
        galeria = [int(x) for x in f.getlist("galeria_id") if x.isdigit() and x not in f.getlist("galeria_treu")]
        for mid in f.getlist("galeria_material"):
            galeria.append(pagines.imatge_de_material(con, mq, int(mid)))
        for nom, dades in await _fitxers(f, "galeria"):
            galeria.append(pagines.desa_imatge(con, mq, dades))
        estat = "publicada" if f.get("accio") == "publica" else "esborrany"
        pagines.desa_landing(con, mq, e["model_id"], e["token"], f.get("titol", ""), f.get("subtitol", ""),
                             portada, seccions, galeria, estat, eid)
        if estat == "esborrany" and e["estat"] == "rebut":
            pagines.canvia_estat(con, eid, "preparant")
    except (pagines.ErrorPagina, ValueError) as err:
        return _torna(f"/cervell/pagines/{eid}", error=str(err))
    return _torna(f"/cervell/pagines/{eid}", ok="Pàgina publicada a les peces" if estat == "publicada" else "Esborrany desat")


# ---------------------------------------------------------------- Pàgina de la peça (clienta)


def _galeta_clienta(marca_id: str) -> str:
    return "hebra_c_" + marca_id.replace("-", "_")


def _clienta_req(request: Request, marca_id: str) -> str | None:
    cid = request.cookies.get(_galeta_clienta(marca_id))
    return cid if marques.clienta(_con(request), marca_id, cid) else None


def _posa_galeta(resp: Response, request: Request, marca_id: str, cid: str) -> None:
    resp.set_cookie(_galeta_clienta(marca_id), cid, max_age=DURADA_CLIENTA_S, httponly=True, samesite="lax",
                    secure=_cfg(request).galeta_segura, path="/t/")


_ROBOTS = ("bot", "crawl", "spider", "preview", "whatsapp", "facebookexternalhit", "slack", "telegram", "discord",
           "curl", "wget", "python-requests", "headless")


@router.get("/t/{token}", response_class=HTMLResponse)
def pagina_peca(request: Request, token: str, v: str = "", ok: str = "", lang: str = ""):
    con = _con(request)
    p = marques.peca(con, token)
    if p is None:
        request.app.state.limit_no_trobada.falla(_ip(request))
        raise HTTPException(404, "Peça no trobada")
    mq = marques.marca(con, p["marca_id"])
    u = usuari_marca(request)
    de_la_marca = (u is not None and u["marca_id"] == p["marca_id"]) or admin_de_galeta(request) is not None
    if p["estat"] == "lliure":
        if de_la_marca:  # etiqueta ja gravada: la marca l'activa en tocar-la
            mods = marques.models(con, p["marca_id"])
            return plantilles.TemplateResponse(request, "peca_activa.html", {
                "marca": mq, "c": marques.config(con, p["marca_id"]), "p": p, "models": mods,
                "seguents": {m["id"]: marques.seguent_numero(con, p["marca_id"], m["id"]) for m in mods},
                "error": request.query_params.get("error")})
        return plantilles.TemplateResponse(request, "peca_lliure.html", {"marca": mq, "c": marques.config(con, p["marca_id"])})
    if p["estat"] == "baixa":
        return plantilles.TemplateResponse(request, "no_trobada.html", {
            "motiu": "baixa", "marca": mq, "c": marques.config(con, p["marca_id"])}, status_code=404)
    cid = _clienta_req(request, p["marca_id"])
    robot = any(r in request.headers.get("user-agent", "").lower() for r in _ROBOTS)
    nova_visita = not (8 <= len(v) <= 40 and v.replace("-", "").replace("_", "").isalnum())
    if nova_visita:
        v = secrets.token_urlsafe(9)
        if not robot and not de_la_marca:  # els tocs de la mateixa marca (proves) no compten
            marques.registra(con, p["marca_id"], "toc", token=token, clienta_id=cid, visita=v)
    ctx = marques.context_peca(con, p, cid)
    idioma = marques.tria_idioma(lang, request.headers.get("accept-language"), ctx["c"]["idiomes"])
    ctx.update({"idioma": idioma, "t": marques.textos(idioma)})
    if ctx["regal"] and nova_visita and not robot and not de_la_marca:
        marques.registra(con, p["marca_id"], "regal_vist", token=token, clienta_id=cid, visita=v)
    ctx.update({"v": v, "ok": ok, "de_la_marca": de_la_marca, "error": request.query_params.get("error"),
                "landing": pagines.landing_de_peca(con, p)})
    return plantilles.TemplateResponse(request, "peca.html", ctx)


def _peca_activa(request: Request, token: str):
    p = marques.peca(_con(request), token)
    if p is None or p["estat"] not in ("activa", "venuda"):
        raise HTTPException(404, "Peça no trobada")
    return p


def _torna_peca(request: Request, token: str, v: str, ok: str = "", error: str = "") -> RedirectResponse:
    url = f"/t/{token}?v={quote(v)}"
    lang = request.query_params.get("lang", "")
    if lang in marques.IDIOMES:
        url += f"&lang={lang}"
    if ok:
        url += f"&ok={quote(ok)}#{ok}"
    if error:
        url += f"&error={quote(error)}"
    return RedirectResponse(url, status_code=303)


def _clienta_o_nova(request: Request, marca_id: str) -> tuple[str, bool]:
    """Identificador de la clienta. Només es crea quan ella fa una acció voluntària (que ho diu al costat)."""
    cid = _clienta_req(request, marca_id)
    if cid:
        return cid, False
    return marques.nova_clienta(_con(request), marca_id), True


def _amb_galeta(resp, request, marca_id, cid, nova):
    if nova:
        _posa_galeta(resp, request, marca_id, cid)
    return resp


@router.post("/t/{token}/activa")
def activa_lot(request: Request, token: str, model_id: str = Form(...), numero: str = Form(""), canal: str = Form(""),
               lloc: str = Form("")):
    p = marques.peca(_con(request), token)
    if p is None:
        raise HTTPException(404, "Peça no trobada")
    u = usuari_marca(request)
    if not ((u is not None and u["marca_id"] == p["marca_id"]) or admin_de_galeta(request)):
        raise HTTPException(403, "Cal entrar a l'espai de la marca per activar peces")
    try:
        marques.activa(_con(request), p["marca_id"], token, int(model_id) if model_id.isdigit() else 0,
                       int(numero) if numero.strip() else None, canal or None, lloc)
    except ValueError as e:
        return RedirectResponse(f"/t/{token}?error={quote(str(e))}", status_code=303)
    return RedirectResponse(f"/t/{token}?ok=activada", status_code=303)


@router.post("/t/{token}/recorda", dependencies=[Depends(_limit)])
def recorda(request: Request, token: str, v: str = Form("")):
    p = _peca_activa(request, token)
    cid, nova = _clienta_o_nova(request, p["marca_id"])
    if nova:
        marques.registra(_con(request), p["marca_id"], "recorda", token=token, clienta_id=cid, visita=v)
    return _amb_galeta(_torna_peca(request, token, v, "recorda"), request, p["marca_id"], cid, nova)


@router.post("/t/{token}/oblida", dependencies=[Depends(_limit)])
def oblida(request: Request, token: str, v: str = Form("")):
    """La clienta pot esborrar-ho tot: perfil, vots, fotos i l'identificador del seu mòbil."""
    p = _peca_activa(request, token)
    cid = _clienta_req(request, p["marca_id"])
    con = _con(request)
    if cid:
        con.execute("DELETE FROM marca_imatge WHERE clienta_id = ?", (cid,))
        con.execute("UPDATE marca_event SET clienta_id = NULL WHERE clienta_id = ?", (cid,))
        con.execute("UPDATE marca_entrada SET clienta_id = NULL WHERE clienta_id = ?", (cid,))
        con.execute("DELETE FROM marca_clienta WHERE id = ?", (cid,))
        con.commit()
    resp = _torna_peca(request, token, v, "oblidada")
    resp.delete_cookie(_galeta_clienta(p["marca_id"]), path="/t/")
    return resp


@router.post("/t/{token}/perfil", dependencies=[Depends(_limit)])
def perfil(request: Request, token: str, v: str = Form(""), franja: str = Form(""), genere: str = Form(""),
           zona: str = Form(""), alies: str = Form("")):
    p = _peca_activa(request, token)
    cid, nova = _clienta_o_nova(request, p["marca_id"])
    try:
        marques.desa_perfil(_con(request), p["marca_id"], cid, franja or None, genere or None, zona, alies)
    except ValueError as e:
        return _amb_galeta(_torna_peca(request, token, v, error=str(e)), request, p["marca_id"], cid, nova)
    return _amb_galeta(_torna_peca(request, token, v, "perfil"), request, p["marca_id"], cid, nova)


@router.post("/t/{token}/vot", dependencies=[Depends(_limit)])
def vot(request: Request, token: str, v: str = Form(""), opcio: str = Form(...)):
    p = _peca_activa(request, token)
    if opcio not in marques.config(_con(request), p["marca_id"])["votacio"]["opcions"]:
        raise HTTPException(400, "Opció desconeguda")
    cid, nova = _clienta_o_nova(request, p["marca_id"])
    marques.registra(_con(request), p["marca_id"], "vot", token=token, clienta_id=cid, visita=v, valor=opcio)
    return _amb_galeta(_torna_peca(request, token, v, "votacio"), request, p["marca_id"], cid, nova)


@router.post("/t/{token}/foto", dependencies=[Depends(_limit)])
async def foto(request: Request, token: str, v: str = Form(""), text: str = Form(""), fitxer: UploadFile = File(...)):
    p = _peca_activa(request, token)
    cid, nova = _clienta_o_nova(request, p["marca_id"])
    dades = await fitxer.read(MAX_FOTO + 1)
    try:
        if len(dades) > MAX_FOTO:
            raise ValueError("La foto és massa gran (8 MB com a molt)")
        marques.desa_foto_clienta(_con(request), p["marca_id"], token, cid, dades, text)
    except ValueError as e:
        return _amb_galeta(_torna_peca(request, token, v, error=str(e)), request, p["marca_id"], cid, nova)
    return _amb_galeta(_torna_peca(request, token, v, "album"), request, p["marca_id"], cid, nova)


@router.post("/t/{token}/regal", dependencies=[Depends(_limit)])
def regal(request: Request, token: str, v: str = Form(""), missatge: str = Form(...)):
    p = _peca_activa(request, token)
    cid, nova = _clienta_o_nova(request, p["marca_id"])
    try:
        marques.escriu_regal(_con(request), token, cid, missatge)
    except ValueError as e:
        return _amb_galeta(_torna_peca(request, token, v, error=str(e)), request, p["marca_id"], cid, nova)
    return _amb_galeta(_torna_peca(request, token, v, "regal"), request, p["marca_id"], cid, nova)


@router.post("/t/{token}/entrada", dependencies=[Depends(_limit)])
def entrada(request: Request, token: str, v: str = Form(""), tipus: str = Form(...), text: str = Form(...)):
    p = _peca_activa(request, token)
    if tipus not in ("cim", "reparacio"):
        raise HTTPException(400, "Tipus desconegut")
    cid, nova = _clienta_o_nova(request, p["marca_id"])
    try:
        marques.afegeix_entrada(_con(request), p["marca_id"], token, cid, tipus, text)
    except ValueError as e:
        return _amb_galeta(_torna_peca(request, token, v, error=str(e)), request, p["marca_id"], cid, nova)
    return _amb_galeta(_torna_peca(request, token, v, "quadern" if tipus == "cim" else "reparacio"), request, p["marca_id"], cid, nova)


@router.post("/t/{token}/bloc", status_code=204, dependencies=[Depends(_limit)])
def bloc(request: Request, token: str, v: str = Form(""), bloc: str = Form(...)):
    """Balisa (sendBeacon) quan la clienta obre un bloc de la pàgina: què miren més."""
    p = _peca_activa(request, token)
    if bloc not in marques.BLOCS:
        raise HTTPException(400, "Bloc desconegut")
    u = usuari_marca(request)
    if u is None or u["marca_id"] != p["marca_id"]:
        marques.registra(_con(request), p["marca_id"], "bloc", token=token, clienta_id=_clienta_req(request, p["marca_id"]),
                         visita=v[:40], valor=bloc)
    return Response(status_code=204)


# ---------------------------------------------------------------- Cervell de Hebra (només admin)


@router.get("/cervell/entra", response_class=HTMLResponse)
def cervell_entra_form(request: Request):
    return _pagina(request, "marca_entra.html", {"seg": "/cervell/", "accio": "/cervell/entra", "titol": "El cervell de Hebra"})


@router.post("/cervell/entra")
def cervell_entra(request: Request, correu: str = Form(...), contrasenya: str = Form(...)):
    """El mateix usuari admin del tauler (/app); deixa la mateixa galeta de sessió."""
    ip = _ip(request)
    limit = request.app.state.limit_sessio
    if limit.bloquejat(ip):
        return _torna("/cervell/entra", error="Massa intents. Torna-ho a provar d'aquí a una estona.")
    fila = auth.autentica(_con(request), correu, contrasenya)
    if fila is None or fila["rol"] != "admin":
        limit.falla(ip)
        return _torna("/cervell/entra", error="Correu o contrasenya incorrectes, o l'usuari no és admin")
    resp = RedirectResponse("/cervell/", status_code=303)
    resp.set_cookie(auth.NOM_GALETA, auth.signa(_cfg(request).secret, fila["id"], versio=fila["versio_sessio"]),
                    max_age=auth.DURADA_SESSIO_S, httponly=True, samesite="lax", secure=_cfg(request).galeta_segura, path="/")
    return resp


@router.get("/cervell/", response_class=HTMLResponse)
def cervell(request: Request, prova: int = 0):
    a = nomes_admin(request)
    con = _con(request)
    d = marques.cervell(con, bool(prova))
    eix = [m["nom"] for m in d["mesos"]]
    usuaris = con.execute("SELECT marca_id, correu, nom, actiu FROM marca_usuari ORDER BY marca_id, correu").fetchall()
    return _pagina(request, "cervell.html", {
        **_cervell_ctx(request, a), "d": d, "prova": prova, "usuaris": usuaris,
        "hi_ha_prova": marques.marca(con, "prova-hebra") is not None,
        "g_mesos": _grafic_linia("Totes les marques per mes", eix, [("Tocs", [m["tocs"] for m in d["mesos"]]),
                                                                    ("Persones", [m["persones"] for m in d["mesos"]])], amplada=720),
        "g_setmanes": _grafic_barres("% de tocs per setmana després de la venda (setmana 1 = 100)",
                                     [f"S{i + 1}" for i in range(12)], [("% de tocs", [None if x is None else x / 100 for x in d["setmanes"]])], "pct", amplada=720),
    })


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/cervell/exporta.xlsx")
def cervell_exporta_xlsx(request: Request, prova: int = 0):
    nomes_admin(request)
    dades = exporta_marques.llibre(_con(request), amb_prova=bool(prova))
    return Response(dades, media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="Hebra - totes les marques - {temps.ara()[:10]}.xlsx"'})


@router.get("/m/{marca_id}/exporta.xlsx")
def m_exporta_xlsx(request: Request, marca_id: str):
    a = acces(request, marca_id)
    dades = exporta_marques.llibre(_con(request), [marca_id])
    return Response(dades, media_type=XLSX, headers={
        "Content-Disposition": f'attachment; filename="{a["marca"]["nom"]} - dades - {temps.ara()[:10]}.xlsx"'})


@router.get("/cervell/exporta.csv")
def cervell_exporta(request: Request, prova: int = 0):
    """Dades en brut per a anàlisi (separador «;» i accents correctes a Excel)."""
    nomes_admin(request)
    return Response("\ufeff" + marques.exporta_csv(_con(request), bool(prova)), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="hebra-dades-brutes-{temps.ara()[:10]}.csv"'})


@router.post("/cervell/marca")
def cervell_marca(request: Request, id: str = Form(...), nom: str = Form(...), color: str = Form("#14457D")):
    nomes_admin(request)
    try:
        marques.crea_marca(_con(request), id.strip().lower(), nom, {"colors": {"principal": color}} if color else None)
    except ValueError as e:
        return _torna("/cervell/", error=str(e))
    return _torna("/cervell/", ok=f"Espai {id} creat")


@router.post("/cervell/usuari")
def cervell_usuari(request: Request, marca_id: str = Form(...), correu: str = Form(...), nom: str = Form(""),
                   contrasenya: str = Form(...)):
    nomes_admin(request)
    con = _con(request)
    try:
        marques.crea_usuari(con, marca_id, correu, nom, contrasenya)
    except ValueError as e:
        return _torna("/cervell/", error=str(e))
    mq = marques.marca(con, marca_id)
    # v0.11: correu de benvinguda amb la informació de privacitat (art. 14 RGPD). Mai porta la contrasenya.
    enviada = benvinguda.envia(_cfg(request), nom, correu.strip(), "espai",
                               str(request.base_url).rstrip("/") + "/m/entra", mq["nom"] if mq else marca_id)
    nota = "correu de benvinguda enviat" if enviada else "sense correu de benvinguda (el correu no està configurat o ha fallat)"
    return _torna("/cervell/", ok=f"Accés creat per a {correu} · {nota}")


@router.post("/cervell/prova")
def cervell_prova(request: Request):
    nomes_admin(request)
    con = _con(request)
    if marques.marca(con, "prova-hebra"):
        marques.refes_prova(con)  # torna a generar les dades simulades; conserva configuració i accessos
        return _torna("/cervell/?prova=1", ok="Dades de la marca de prova refetes (6 mesos simulats)")
    marques.omple_prova(con)
    return _torna("/cervell/?prova=1", ok="Marca de prova creada amb 6 mesos de dades simulades")
