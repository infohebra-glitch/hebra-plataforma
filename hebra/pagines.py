"""Pàgina pròpia de cada disseny (v0.10).

La marca envia què vol que expliqui la pàgina i tot el material (fotos, vídeos, PDF, enllaços).
L'equip de Hebra la prepara i la publica: per a totes les peces d'un disseny o per a una peça
concreta (la de la peça té prioritat). La pàgina surt a dalt de tot quan la clienta toca l'etiqueta.
"""

from __future__ import annotations

import json
import re
import sqlite3

from . import imatges, marques

MAX_FITXER = 50 * 1024 * 1024        # per fitxer (el túnel no deixa passar peticions de més de 100 MB)
MAX_FITXERS = 30                     # per enviament
MAX_SECCIONS = 8
MAX_GALERIA = 24
ESTATS = {"rebut": "Rebut", "preparant": "L'estem preparant", "publicat": "Publicada", "arxivat": "Arxivat"}

# Tipus que acceptem com a material. Les imatges es poden veure al navegador; la resta es baixa.
TIPUS = {
    "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif",
    "heic": "image/heic", "heif": "image/heif",
    "mp4": "video/mp4", "mov": "video/quicktime", "m4v": "video/x-m4v", "webm": "video/webm",
    "pdf": "application/pdf", "txt": "text/plain",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "ppt": "application/vnd.ms-powerpoint",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "key": "application/vnd.apple.keynote", "pages": "application/vnd.apple.pages",
    "zip": "application/zip",
}
IMATGE_VISIBLE = {"image/jpeg", "image/png", "image/webp", "image/gif"}


class ErrorPagina(ValueError):
    pass


def _ext(nom: str) -> str:
    return nom.rsplit(".", 1)[-1].lower() if "." in nom else ""


def nom_net(nom: str) -> str:
    nom = re.sub(r"[^\w.\- ()]+", "_", (nom or "fitxer").strip())[:120]
    return nom or "fitxer"


def mime_de(nom: str) -> str | None:
    return TIPUS.get(_ext(nom))


def _model_de_la_marca(con, marca_id: str, model_id) -> sqlite3.Row:
    m = marques.model(con, marca_id, model_id)
    if m is None:
        raise ErrorPagina("Aquest disseny no és d'aquesta marca")
    return m


def _peca_del_model(con, marca_id: str, model_id: int, token: str | None) -> str | None:
    if not token:
        return None
    p = con.execute("SELECT token FROM marca_peca WHERE token = ? AND marca_id = ? AND model_id = ?",
                    (token, marca_id, model_id)).fetchone()
    if p is None:
        raise ErrorPagina("Aquesta peça no és d'aquest disseny")
    return p["token"]


# ---------------------------------------------------------------- Encàrrecs de la marca


def nou_encarrec(con, marca_id: str, model_id, text: str, enllacos: str = "", token: str | None = None,
                 fitxers: list[tuple[str, bytes]] | None = None) -> int:
    m = _model_de_la_marca(con, marca_id, model_id)
    token = _peca_del_model(con, marca_id, m["id"], token)
    text = marques.neteja_text(text, 6000)
    enllacos = marques.neteja_text(enllacos, 2000)
    fitxers = [(n, d) for n, d in (fitxers or []) if d]
    if not text and not fitxers and not enllacos:
        raise ErrorPagina("Explica'ns què vols o afegeix algun fitxer")
    if len(fitxers) > MAX_FITXERS:
        raise ErrorPagina(f"Com a molt {MAX_FITXERS} fitxers per enviament")
    for nom, dades in fitxers:
        if mime_de(nom) is None:
            raise ErrorPagina(f"«{nom}»: aquest tipus de fitxer no l'acceptem (fotos, vídeos, PDF o documents)")
        if len(dades) > MAX_FITXER:
            raise ErrorPagina(f"«{nom}» fa més de {MAX_FITXER // (1024 * 1024)} MB: envia'l com a enllaç")
    ara = marques.ara()
    cur = con.execute("""INSERT INTO marca_encarrec (marca_id, model_id, token, text, enllacos, creat, actualitzat)
                         VALUES (?, ?, ?, ?, ?, ?, ?)""", (marca_id, m["id"], token, text, enllacos or None, ara, ara))
    eid = cur.lastrowid
    for nom, dades in fitxers:
        con.execute("""INSERT INTO marca_material (encarrec_id, marca_id, nom, mime, mida, dades, ts)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""", (eid, marca_id, nom_net(nom), mime_de(nom), len(dades), dades, ara))
    con.commit()
    return eid


def afegeix_material(con, marca_id: str, eid: int, fitxers: list[tuple[str, bytes]]) -> int:
    e = encarrec(con, eid, marca_id)
    if e is None:
        raise ErrorPagina("Encàrrec desconegut")
    n = 0
    for nom, dades in fitxers:
        if not dades:
            continue
        if mime_de(nom) is None or len(dades) > MAX_FITXER:
            raise ErrorPagina(f"«{nom}» no es pot afegir (tipus o mida)")
        con.execute("""INSERT INTO marca_material (encarrec_id, marca_id, nom, mime, mida, dades, ts)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""", (eid, marca_id, nom_net(nom), mime_de(nom), len(dades), dades,
                                                         marques.ara()))
        n += 1
    con.execute("UPDATE marca_encarrec SET actualitzat = ? WHERE id = ?", (marques.ara(), eid))
    con.commit()
    return n


def encarrec(con, eid, marca_id: str | None = None) -> dict | None:
    e = con.execute("""SELECT e.*, m.nom model_nom, m.colleccio, mq.nom marca_nom, p.numero
                       FROM marca_encarrec e JOIN marca mq ON mq.id = e.marca_id
                       LEFT JOIN marca_model m ON m.id = e.model_id LEFT JOIN marca_peca p ON p.token = e.token
                       WHERE e.id = ?""", (eid,)).fetchone()
    if e is None or (marca_id and e["marca_id"] != marca_id):
        return None
    d = dict(e)
    d["materials"] = [dict(r) for r in con.execute(
        "SELECT id, nom, mime, mida, ts FROM marca_material WHERE encarrec_id = ? ORDER BY id", (eid,))]
    for mt in d["materials"]:
        mt["imatge"] = mt["mime"] in IMATGE_VISIBLE
    d["estat_nom"] = ESTATS.get(d["estat"], d["estat"])
    return d


def encarrecs(con, marca_id: str | None = None, model_id=None, estats: tuple[str, ...] | None = None,
              amb_prova: bool = True) -> list[dict]:
    sql = """SELECT e.*, m.nom model_nom, mq.nom marca_nom, mq.prova, p.numero,
                    (SELECT COUNT(*) FROM marca_material x WHERE x.encarrec_id = e.id) n_fitxers
             FROM marca_encarrec e JOIN marca mq ON mq.id = e.marca_id
             LEFT JOIN marca_model m ON m.id = e.model_id LEFT JOIN marca_peca p ON p.token = e.token WHERE 1 = 1"""
    args: list = []
    if marca_id:
        sql += " AND e.marca_id = ?"
        args.append(marca_id)
    if model_id is not None:
        sql += " AND e.model_id = ?"
        args.append(model_id)
    if estats:
        sql += f" AND e.estat IN ({','.join('?' * len(estats))})"
        args += list(estats)
    if not amb_prova:
        sql += " AND mq.prova = 0"
    sql += " ORDER BY CASE e.estat WHEN 'rebut' THEN 0 WHEN 'preparant' THEN 1 ELSE 2 END, e.id DESC"
    res = []
    for r in con.execute(sql, args):
        d = dict(r)
        d["estat_nom"] = ESTATS.get(d["estat"], d["estat"])
        res.append(d)
    return res


def canvia_estat(con, eid: int, estat: str, nota: str | None = None) -> None:
    if estat not in ESTATS:
        raise ErrorPagina("Estat desconegut")
    con.execute("UPDATE marca_encarrec SET estat = ?, nota_hebra = COALESCE(?, nota_hebra), actualitzat = ? WHERE id = ?",
                (estat, marques.neteja_text(nota, 1000) if nota is not None else None, marques.ara(), eid))
    con.commit()


def material(con, mid) -> sqlite3.Row | None:
    return con.execute("SELECT * FROM marca_material WHERE id = ?", (mid,)).fetchone()


# ---------------------------------------------------------------- La pàgina feta


def desa_imatge(con, marca_id: str, dades: bytes) -> int:
    try:
        net, mime = imatges.normalitza(dades)
    except imatges.ErrorImatge as e:
        raise ErrorPagina(str(e)) from e
    cur = con.execute("INSERT INTO marca_landing_imatge (marca_id, dades, mime, ts) VALUES (?, ?, ?, ?)",
                      (marca_id, net, mime, marques.ara()))
    con.commit()
    return cur.lastrowid


def imatge_de_material(con, marca_id: str, mid) -> int:
    """Fa servir una foto que ha enviat la marca directament a la pàgina."""
    mt = material(con, mid)
    if mt is None or mt["marca_id"] != marca_id or not mt["mime"].startswith("image/"):
        raise ErrorPagina("Aquesta foto no és d'aquesta marca")
    return desa_imatge(con, marca_id, mt["dades"])


def imatge(con, iid) -> sqlite3.Row | None:
    return con.execute("SELECT * FROM marca_landing_imatge WHERE id = ?", (iid,)).fetchone()


def _decodifica(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    d["seccions"] = json.loads(d["seccions"] or "[]")
    d["galeria"] = json.loads(d["galeria"] or "[]")
    return d


def landing(con, marca_id: str, model_id, token: str | None = None) -> dict | None:
    if token:
        r = con.execute("SELECT * FROM marca_landing WHERE token = ? AND marca_id = ?", (token, marca_id)).fetchone()
    else:
        r = con.execute("SELECT * FROM marca_landing WHERE model_id = ? AND token IS NULL AND marca_id = ?",
                        (model_id, marca_id)).fetchone()
    return _decodifica(r)


def desa_landing(con, marca_id: str, model_id, token: str | None, titol: str, subtitol: str,
                 portada_id: int | None, seccions: list[dict], galeria: list[int], estat: str = "esborrany",
                 encarrec_id: int | None = None) -> int:
    m = _model_de_la_marca(con, marca_id, model_id)
    token = _peca_del_model(con, marca_id, m["id"], token)
    if estat not in ("esborrany", "publicada"):
        raise ErrorPagina("Estat desconegut")
    nets = []
    for s in seccions[:MAX_SECCIONS]:
        t, x = marques.neteja_text(s.get("titol"), 120), marques.neteja_text(s.get("text"), 3000)
        if t or x or s.get("imatge_id"):
            nets.append({"titol": t, "text": x, "imatge_id": s.get("imatge_id")})
    ids_propis = {r[0] for r in con.execute("SELECT id FROM marca_landing_imatge WHERE marca_id = ?", (marca_id,))}
    for iid in [portada_id, *galeria, *[s["imatge_id"] for s in nets]]:
        if iid is not None and iid not in ids_propis:
            raise ErrorPagina("Una de les fotos no és d'aquesta marca")
    existent = landing(con, marca_id, m["id"], token)
    vals = (marques.neteja_text(titol, 140), marques.neteja_text(subtitol, 400), portada_id,
            json.dumps(nets, ensure_ascii=False), json.dumps(galeria[:MAX_GALERIA]), estat, encarrec_id, marques.ara())
    if existent:
        con.execute("""UPDATE marca_landing SET titol = ?, subtitol = ?, portada_id = ?, seccions = ?, galeria = ?,
                       estat = ?, encarrec_id = COALESCE(?, encarrec_id), actualitzada = ? WHERE id = ?""",
                    (*vals, existent["id"]))
        lid = existent["id"]
    else:
        cur = con.execute("""INSERT INTO marca_landing (titol, subtitol, portada_id, seccions, galeria, estat,
                             encarrec_id, actualitzada, marca_id, model_id, token)
                             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (*vals, marca_id, m["id"], token))
        lid = cur.lastrowid
    if encarrec_id and estat == "publicada":
        con.execute("UPDATE marca_encarrec SET estat = 'publicat', actualitzat = ? WHERE id = ?", (marques.ara(), encarrec_id))
    con.commit()
    return lid


def landing_de_peca(con, p) -> dict | None:
    """La pàgina publicada que veu la clienta: la de la peça si n'hi ha, si no la del disseny."""
    if p is None or not p["model_id"]:
        return None
    for tok in (p["token"], None):
        d = landing(con, p["marca_id"], p["model_id"], tok)
        if d and d["estat"] == "publicada":
            return d
    return None


def estat_per_disseny(con, marca_id: str) -> list[dict]:
    """Per a la pantalla «Pàgines»: cada disseny amb la seva pàgina i l'últim enviament."""
    res = []
    for m in marques.models(con, marca_id):
        lnd = landing(con, marca_id, m["id"])
        ultim = con.execute("SELECT * FROM marca_encarrec WHERE model_id = ? ORDER BY id DESC LIMIT 1",
                            (m["id"],)).fetchone()
        peces_propies = con.execute("SELECT COUNT(*) FROM marca_landing WHERE model_id = ? AND token IS NOT NULL "
                                    "AND estat = 'publicada'", (m["id"],)).fetchone()[0]
        if lnd and lnd["estat"] == "publicada":
            estat, nom = "publicada", "Pàgina publicada"
        elif ultim and ultim["estat"] in ("rebut", "preparant"):
            estat, nom = ultim["estat"], ESTATS[ultim["estat"]]
        else:
            estat, nom = "cap", "Encara sense pàgina"
        res.append({"m": m, "landing": lnd, "ultim": ultim, "estat": estat, "estat_nom": nom,
                    "peces_propies": peces_propies})
    return res
