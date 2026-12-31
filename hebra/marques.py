"""Marques sense botiga (v0.9): espais per a marques que només fan servir l'NFC.

Briss (venda per Instagram), Nòmada Pirineu (web, refugis, fires)... No tenen provador ni lector
UHF: cada peça porta una etiqueta NFC amb un enllaç únic `/t/{token}` que obre la pàgina de la
peça, personalitzada amb els colors, el logo i els blocs de cada marca.

Tres parts (docs/MARQUES-SENSE-BOTIGA.md):
  * la clienta: pàgina de la peça (història, número 12/40, mode regal, àlbum de fotos, votació,
    quadern de cims, reparació, perfil voluntari);
  * la marca: el seu espai (/m/{marca}) amb peces, activació, comunitat, clientes, històric mensual
    i recomanacions;
  * Hebra: el «cervell» (/cervell), només admin, amb totes les marques juntes i les dades netes.

Etiquetes de dues maneres: buides que la marca grava sota demanda des del mòbil (`nova_peca`) o
lots ja gravats (`genera_lot`) que la marca activa en tocar-los.

Privacitat: la clienta només té un identificador aleatori al mòbil si ho accepta. Mai nom real,
correu ni telèfon. Per sota de 14 anys no es guarda el perfil.
"""

import json
import re
import secrets
import sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from . import auth, temps

CANALS = {"instagram": "Instagram", "fira": "Fira", "botiga": "Botiga d'un altre", "web": "Web", "altres": "Altres"}
FRANGES = ("<14", "14-17", "18-24", "25-34", "35-44", "45-54", "55+", "no")
GENERES = ("dona", "home", "altre", "no")
TIPUS_EVENT = ("toc", "bloc", "vot", "foto", "regal_escrit", "regal_vist", "perfil", "cim", "reparacio",
               "activa", "venda", "recorda")
BLOCS = {  # blocs que la marca pot ensenyar o amagar a la pàgina de la peça
    "historia": "Història de la marca",
    "numero": "Número de la peça (12/40)",
    "regal": "Mode regal",
    "album": "Àlbum de fotos de clients",
    "votacio": "Votació",
    "quadern": "Quadern de cims",
    "reparacio": "Demanar una reparació",
    "on_trobar": "On la pots trobar",
    "composicio": "Composició i cura",
    "perfil": "Perfil voluntari (edat, gènere, zona)",
}
IDIOMES = ("ca", "es", "en", "fr")
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,30}$")
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{10,40}$")
_CLIENTA = re.compile(r"^[A-Za-z0-9_-]{16,40}$")
NOM_GALETA_MARCA = "hebra_marca"
MAX_FOTOS_DIA_CLIENTA = 5
MAX_TEXT = 500


def ara() -> str:
    return temps.ara()


# ---------------------------------------------------------------- Configuració de cada espai


def config_defecte(nom: str) -> dict:
    return {
        "colors": {"principal": "#14457D", "fons": "#F9F9F9", "text": "#1B1A19"},
        "eslogan": "",
        "historia": "",
        "blocs": {b: b in ("historia", "numero", "album", "composicio", "perfil", "regal") for b in BLOCS},
        "ordre": list(BLOCS),
        "camps": [],                     # camps propis: [{"id", "nom"}]
        "idiomes": ["ca"],
        "votacio": {"pregunta": "", "opcions": []},
        "punts_venda": [],               # on la pots trobar
        "instagram": "",
        "logo_id": None,
    }


PRESETS = {
    "briss": {
        "nom": "Briss",
        "config": {
            "colors": {"principal": "#C2185B", "fons": "#FDF3F7", "text": "#2A2627"},
            "eslogan": "Neckies fets a mà al Pirineu",
            "historia": "",
            "blocs": {"historia": True, "numero": True, "regal": True, "album": True, "votacio": True,
                      "quadern": False, "reparacio": False, "on_trobar": False, "composicio": True, "perfil": True},
            "ordre": ["regal", "historia", "album", "votacio", "composicio", "perfil", "numero", "quadern",
                      "reparacio", "on_trobar"],
            "idiomes": ["ca", "es", "en"],
            "instagram": "briss.pyrenees",
            "votacio": {"pregunta": "Quin vols al proper drop?", "opcions": []},
        },
    },
    "nomada": {
        "nom": "Nòmada Pirineu",
        "config": {
            "colors": {"principal": "#A3241C", "fons": "#F4F2EE", "text": "#232222"},
            "eslogan": "Roba de muntanya del Pallars",
            "historia": "",
            "blocs": {"historia": True, "numero": False, "regal": False, "album": True, "votacio": False,
                      "quadern": True, "reparacio": True, "on_trobar": True, "composicio": True, "perfil": True},
            "ordre": ["historia", "quadern", "album", "reparacio", "on_trobar", "composicio", "perfil", "votacio",
                      "regal", "numero"],
            "idiomes": ["ca", "es", "en", "fr"],
            "punts_venda": [],
        },
    },
}


def _fusiona(base: dict, nou: dict) -> dict:
    res = dict(base)
    for k, v in nou.items():
        res[k] = _fusiona(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return res


def config(con: sqlite3.Connection, marca_id: str) -> dict:
    fila = con.execute("SELECT nom, config_json FROM marca WHERE id = ?", (marca_id,)).fetchone()
    if fila is None:
        raise KeyError(marca_id)
    return _fusiona(config_defecte(fila["nom"]), json.loads(fila["config_json"] or "{}"))


def marca(con: sqlite3.Connection, marca_id: str | None) -> sqlite3.Row | None:
    if not marca_id or not _SLUG.match(marca_id):
        return None
    return con.execute("SELECT * FROM marca WHERE id = ?", (marca_id,)).fetchone()


def crea_marca(con: sqlite3.Connection, marca_id: str, nom: str, cfg: dict | None = None, prova: bool = False) -> None:
    if not _SLUG.match(marca_id):
        raise ValueError("L'identificador només pot tenir minúscules, xifres i guions (2-31 caràcters)")
    if not nom.strip():
        raise ValueError("Cal un nom")
    if marca(con, marca_id):
        raise ValueError(f"Ja existeix la marca {marca_id}")
    c = _fusiona(config_defecte(nom), cfg or {})
    con.execute("INSERT INTO marca (id, nom, config_json, prova, creada) VALUES (?, ?, ?, ?, ?)",
                (marca_id, nom.strip()[:60], json.dumps(c, ensure_ascii=False), int(prova), ara()))
    con.commit()


def crea_espais_inicials(con: sqlite3.Connection) -> list[str]:
    """Briss i Nòmada Pirineu (idempotent: si ja hi són, no es toquen)."""
    fets = []
    for mid, p in PRESETS.items():
        if not marca(con, mid):
            crea_marca(con, mid, p["nom"], p["config"])
            fets.append(mid)
    return fets


def neteja_text(text: str | None, maxim: int = MAX_TEXT) -> str:
    return "".join(c for c in (text or "") if c.isprintable() or c == "\n").strip()[:maxim]


def desa_config(con: sqlite3.Connection, marca_id: str, canvis: dict) -> dict:
    """Valida i desa la personalització que fa la marca des del seu espai."""
    c = config(con, marca_id)
    for k in ("principal", "fons", "text"):
        v = (canvis.get("colors") or {}).get(k)
        if v:
            if not _HEX.match(v):
                raise ValueError(f"Color no vàlid: {v}")
            c["colors"][k] = v.upper()
    for k, maxim in (("eslogan", 120), ("historia", 2000), ("instagram", 40)):
        if k in canvis:
            c[k] = neteja_text(canvis[k], maxim).lstrip("@") if k == "instagram" else neteja_text(canvis[k], maxim)
    if "blocs" in canvis:
        c["blocs"] = {b: bool(canvis["blocs"].get(b)) for b in BLOCS}
    if "idiomes" in canvis:
        idi = [i for i in canvis["idiomes"] if i in IDIOMES]
        c["idiomes"] = idi or ["ca"]
    if "camps" in canvis:
        camps = []
        for nom in canvis["camps"][:8]:
            nom = neteja_text(nom, 40)
            if nom:
                camps.append({"id": re.sub(r"[^a-z0-9]+", "_", nom.lower()).strip("_")[:30] or f"camp{len(camps)}",
                              "nom": nom})
        c["camps"] = camps
    if "votacio" in canvis:
        v = canvis["votacio"]
        c["votacio"] = {"pregunta": neteja_text(v.get("pregunta"), 120),
                        "opcions": [o for o in (neteja_text(x, 60) for x in v.get("opcions", [])[:6]) if o]}
    if "punts_venda" in canvis:
        c["punts_venda"] = [p for p in (neteja_text(x, 80) for x in canvis["punts_venda"][:30]) if p]
    if "logo_id" in canvis:
        c["logo_id"] = canvis["logo_id"]
    con.execute("UPDATE marca SET config_json = ? WHERE id = ?", (json.dumps(c, ensure_ascii=False), marca_id))
    con.commit()
    return c


# ---------------------------------------------------------------- Usuaris de la marca


def crea_usuari(con: sqlite3.Connection, marca_id: str, correu: str, nom: str, contrasenya: str) -> int:
    correu = correu.strip().lower()
    if not marca(con, marca_id):
        raise ValueError(f"Marca desconeguda: {marca_id}")
    if "@" not in correu:
        raise ValueError("Correu no vàlid")
    if len(contrasenya) < 10:
        raise ValueError("La contrasenya ha de tenir 10 caràcters o més")
    if con.execute("SELECT 1 FROM marca_usuari WHERE correu = ?", (correu,)).fetchone():
        raise ValueError("Ja hi ha un usuari amb aquest correu")
    cur = con.execute("INSERT INTO marca_usuari (marca_id, correu, nom, hash_contrasenya, creat) VALUES (?, ?, ?, ?, ?)",
                      (marca_id, correu, nom.strip()[:60] or correu, auth.hash_contrasenya(contrasenya), ara()))
    con.commit()
    return cur.lastrowid


def autentica(con: sqlite3.Connection, correu: str, contrasenya: str) -> sqlite3.Row | None:
    fila = con.execute("SELECT * FROM marca_usuari WHERE correu = ? AND actiu = 1", (correu.strip().lower(),)).fetchone()
    if fila is None:
        auth.comprova_contrasenya(contrasenya, auth._HASH_FALS)
        return None
    return fila if auth.comprova_contrasenya(contrasenya, fila["hash_contrasenya"]) else None


def secret_marca(secret: str) -> str:
    """Clau pròpia per a les galetes de marca: una galeta del tauler no val aquí ni a l'inrevés."""
    return secret + ":marques"


def usuari_de_galeta(con: sqlite3.Connection, secret: str, testimoni: str | None) -> sqlite3.Row | None:
    dades = auth.llegeix(secret_marca(secret), testimoni) if testimoni else None
    if not dades:
        return None
    fila = con.execute("SELECT * FROM marca_usuari WHERE id = ? AND actiu = 1", (dades[0],)).fetchone()
    return fila if fila and fila["versio_sessio"] == dades[1] else None


# ---------------------------------------------------------------- Models i peces


def desa_model(con: sqlite3.Connection, marca_id: str, nom: str, colleccio: str = "", unitats: int | None = None,
               historia: str = "", composicio: str = "", camps: dict | None = None, model_id: int | None = None) -> int:
    nom = neteja_text(nom, 80)
    if not nom:
        raise ValueError("El model necessita un nom")
    if unitats is not None and not (0 < unitats <= 100000):
        raise ValueError("Unitats no vàlides")
    camps_ok = {k: neteja_text(v, 200) for k, v in (camps or {}).items()
                if k in {c["id"] for c in config(con, marca_id)["camps"]}}
    vals = (nom, neteja_text(colleccio, 60), unitats, neteja_text(historia, 2000), neteja_text(composicio, 600),
            json.dumps(camps_ok, ensure_ascii=False))
    if model_id:
        cur = con.execute("""UPDATE marca_model SET nom=?, colleccio=?, unitats=?, historia=?, composicio=?, camps_json=?
                             WHERE id = ? AND marca_id = ?""", vals + (model_id, marca_id))
        if cur.rowcount == 0:
            raise ValueError("Model desconegut")
        con.commit()
        return model_id
    cur = con.execute("""INSERT INTO marca_model (marca_id, nom, colleccio, unitats, historia, composicio, camps_json, creat)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", (marca_id,) + vals + (ara(),))
    con.commit()
    return cur.lastrowid


def models(con: sqlite3.Connection, marca_id: str) -> list[sqlite3.Row]:
    return con.execute("SELECT * FROM marca_model WHERE marca_id = ? AND actiu = 1 ORDER BY colleccio, nom",
                       (marca_id,)).fetchall()


def model(con: sqlite3.Connection, marca_id: str, model_id) -> sqlite3.Row | None:
    try:
        model_id = int(model_id)
    except (TypeError, ValueError):
        return None
    return con.execute("SELECT * FROM marca_model WHERE id = ? AND marca_id = ?", (model_id, marca_id)).fetchone()


def _nou_token() -> str:
    return secrets.token_urlsafe(9)  # 12 caràcters: impossible d'endevinar, curt per a l'etiqueta


def nova_peca(con: sqlite3.Connection, marca_id: str, origen: str = "demanda") -> str:
    token = _nou_token()
    con.execute("INSERT INTO marca_peca (token, marca_id, origen, creada) VALUES (?, ?, ?, ?)",
                (token, marca_id, origen, ara()))
    con.commit()
    return token


def genera_lot(con: sqlite3.Connection, marca_id: str, n: int) -> list[str]:
    """Enllaços per gravar a fàbrica (etiquetes «ja gravades»). La marca les activa en tocar-les."""
    if not 1 <= n <= 5000:
        raise ValueError("Entre 1 i 5.000 etiquetes per lot")
    tokens = []
    for _ in range(n):
        t = _nou_token()
        con.execute("INSERT INTO marca_peca (token, marca_id, origen, creada) VALUES (?, ?, 'lot', ?)",
                    (t, marca_id, ara()))
        tokens.append(t)
    con.commit()
    return tokens


def peca(con: sqlite3.Connection, token: str | None) -> sqlite3.Row | None:
    if not token or not _TOKEN.match(token):
        return None
    return con.execute("""SELECT p.*, m.nom AS model_nom, m.colleccio, m.unitats, m.historia AS model_historia,
                                 m.composicio, m.camps_json, m.imatge_id
                          FROM marca_peca p LEFT JOIN marca_model m ON m.id = p.model_id WHERE p.token = ?""",
                       (token,)).fetchone()


def activa(con: sqlite3.Connection, marca_id: str, token: str, model_id: int, numero: int | None,
           canal: str | None, lloc: str | None = None) -> None:
    p = peca(con, token)
    if p is None or p["marca_id"] != marca_id:
        raise ValueError("Aquesta etiqueta no és d'aquesta marca")
    if model(con, marca_id, model_id) is None:
        raise ValueError("Tria un model")
    if canal and canal not in CANALS:
        raise ValueError("Canal desconegut")
    if numero is not None:
        if not 0 < numero <= 100000:
            raise ValueError("Número no vàlid")
        repetida = con.execute("""SELECT token FROM marca_peca WHERE marca_id = ? AND model_id = ? AND numero = ?
                                  AND token != ? AND estat != 'baixa'""", (marca_id, model_id, numero, token)).fetchone()
        if repetida:
            raise ValueError(f"Ja hi ha una peça d'aquest model amb el número {numero}")
    con.execute("""UPDATE marca_peca SET model_id = ?, numero = ?, canal = ?, lloc = ?,
                   estat = CASE WHEN estat = 'venuda' THEN 'venuda' ELSE 'activa' END,
                   activada = COALESCE(activada, ?) WHERE token = ?""",
                (model_id, numero, canal, neteja_text(lloc, 80) or None, ara(), token))
    registra(con, marca_id, "activa", token=token, valor=canal)


def seguent_numero(con: sqlite3.Connection, marca_id: str, model_id: int) -> int:
    n = con.execute("SELECT MAX(numero) FROM marca_peca WHERE marca_id = ? AND model_id = ? AND estat != 'baixa'",
                    (marca_id, model_id)).fetchone()[0]
    return (n or 0) + 1


def marca_venuda(con: sqlite3.Connection, marca_id: str, token: str, preu: float | None = None,
                 canal: str | None = None, quan: str | None = None) -> None:
    p = peca(con, token)
    if p is None or p["marca_id"] != marca_id or p["estat"] == "lliure":
        raise ValueError("Peça desconeguda o encara no activada")
    if canal and canal not in CANALS:
        raise ValueError("Canal desconegut")
    if preu is not None and not 0 <= preu < 100000:
        raise ValueError("Preu no vàlid")
    quan = quan or ara()
    con.execute("UPDATE marca_peca SET estat = 'venuda', venuda = ?, preu_eur = COALESCE(?, preu_eur), "
                "canal = COALESCE(?, canal) WHERE token = ?", (quan, preu, canal, token))
    registra(con, marca_id, "venda", token=token, valor=canal or p["canal"], ts=quan)


# ---------------------------------------------------------------- Clientes i esdeveniments


def nova_clienta(con: sqlite3.Connection, marca_id: str) -> str:
    cid = secrets.token_urlsafe(18)
    con.execute("INSERT INTO marca_clienta (id, marca_id, creada, consentiment) VALUES (?, ?, ?, ?)",
                (cid, marca_id, ara(), ara()))
    con.commit()
    return cid


def clienta(con: sqlite3.Connection, marca_id: str, cid: str | None) -> sqlite3.Row | None:
    if not cid or not _CLIENTA.match(cid):
        return None
    return con.execute("SELECT * FROM marca_clienta WHERE id = ? AND marca_id = ?", (cid, marca_id)).fetchone()


def codi_clienta(cid: str) -> str:
    """Nom curt que veu la marca («Client 7KQ2»): no diu res de la persona."""
    return "Client " + re.sub(r"[^A-Z0-9]", "", cid.upper())[:4]


def desa_perfil(con: sqlite3.Connection, marca_id: str, cid: str, franja: str | None, genere: str | None,
                zona: str | None, alies: str | None = None) -> None:
    if franja and franja not in FRANGES:
        raise ValueError("Franja d'edat no vàlida")
    if genere and genere not in GENERES:
        raise ValueError("Gènere no vàlid")
    if franja == "<14":  # menors de 14: no se'n guarda res
        con.execute("UPDATE marca_clienta SET franja_edat = NULL, genere = NULL, zona = NULL, alies = NULL WHERE id = ?",
                    (cid,))
        con.commit()
        return
    con.execute("UPDATE marca_clienta SET franja_edat = ?, genere = ?, zona = ?, alies = ? WHERE id = ? AND marca_id = ?",
                (franja or None, genere or None, neteja_text(zona, 40) or None, neteja_text(alies, 30) or None,
                 cid, marca_id))
    registra(con, marca_id, "perfil", clienta_id=cid)


def registra(con: sqlite3.Connection, marca_id: str, tipus: str, token: str | None = None, clienta_id: str | None = None,
             visita: str | None = None, valor: str | None = None, ts: str | None = None) -> None:
    if tipus not in TIPUS_EVENT:
        raise ValueError(f"Esdeveniment desconegut: {tipus}")
    con.execute("INSERT INTO marca_event (marca_id, token, clienta_id, visita, tipus, valor, ts) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (marca_id, token, clienta_id, visita, tipus, (valor or None) and str(valor)[:200], ts or ara()))
    con.commit()


def escriu_regal(con: sqlite3.Connection, token: str, cid: str, missatge: str) -> None:
    missatge = neteja_text(missatge, 280)
    if not missatge:
        raise ValueError("Escriu el missatge")
    p = peca(con, token)
    con.execute("UPDATE marca_peca SET regal_missatge = ?, regal_clienta = ? WHERE token = ?", (missatge, cid, token))
    registra(con, p["marca_id"], "regal_escrit", token=token, clienta_id=cid)


def desa_foto_clienta(con: sqlite3.Connection, marca_id: str, token: str, cid: str, dades: bytes, text: str = "") -> int:
    from . import imatges
    avui = ara()[:10]
    n = con.execute("SELECT COUNT(*) FROM marca_imatge WHERE clienta_id = ? AND substr(ts, 1, 10) = ?",
                    (cid, avui)).fetchone()[0]
    if n >= MAX_FOTOS_DIA_CLIENTA:
        raise ValueError("Ja has pujat moltes fotos avui. Torna-ho a provar demà.")
    net, mime = imatges.normalitza(dades)
    cur = con.execute("""INSERT INTO marca_imatge (marca_id, tipus, token, clienta_id, text, dades, mime, ts)
                         VALUES (?, 'clienta', ?, ?, ?, ?, ?, ?)""",
                      (marca_id, token, cid, neteja_text(text, 140), net, mime, ara()))
    con.commit()
    registra(con, marca_id, "foto", token=token, clienta_id=cid, valor=str(cur.lastrowid))
    return cur.lastrowid


def desa_imatge_marca(con: sqlite3.Connection, marca_id: str, tipus: str, dades: bytes) -> int:
    from . import imatges
    net, mime = imatges.normalitza(dades)
    cur = con.execute("INSERT INTO marca_imatge (marca_id, tipus, estat, dades, mime, ts) VALUES (?, ?, 'aprovada', ?, ?, ?)",
                      (marca_id, tipus, net, mime, ara()))
    con.commit()
    return cur.lastrowid


def revisa_foto(con: sqlite3.Connection, marca_id: str, foto_id: int, estat: str) -> None:
    if estat not in ("aprovada", "rebutjada"):
        raise ValueError("Estat no vàlid")
    cur = con.execute("UPDATE marca_imatge SET estat = ? WHERE id = ? AND marca_id = ? AND tipus = 'clienta'",
                      (estat, foto_id, marca_id))
    if cur.rowcount == 0:
        raise ValueError("Foto desconeguda")
    con.commit()


def afegeix_entrada(con: sqlite3.Connection, marca_id: str, token: str, cid: str | None, tipus: str, text: str) -> None:
    text = neteja_text(text, 200)
    if not text:
        raise ValueError("Escriu-hi alguna cosa")
    con.execute("INSERT INTO marca_entrada (marca_id, token, clienta_id, tipus, text, ts) VALUES (?, ?, ?, ?, ?, ?)",
                (marca_id, token, cid, tipus, text, ara()))
    con.commit()
    registra(con, marca_id, tipus, token=token, clienta_id=cid, valor=text[:60])


# ---------------------------------------------------------------- Dades per a la pàgina de la peça


def context_peca(con: sqlite3.Connection, p: sqlite3.Row, cid: str | None) -> dict:
    c = config(con, p["marca_id"])
    m = marca(con, p["marca_id"])
    fotos = con.execute("""SELECT id, text FROM marca_imatge WHERE marca_id = ? AND tipus = 'clienta' AND estat = 'aprovada'
                           AND token IN (SELECT token FROM marca_peca WHERE model_id IS ? AND marca_id = ?)
                           ORDER BY id DESC LIMIT 12""", (p["marca_id"], p["model_id"], p["marca_id"])).fetchall()
    n_fotos = con.execute("""SELECT COUNT(*) FROM marca_imatge WHERE marca_id = ? AND tipus = 'clienta' AND estat = 'aprovada'
                             AND token IN (SELECT token FROM marca_peca WHERE model_id IS ? AND marca_id = ?)""",
                          (p["marca_id"], p["model_id"], p["marca_id"])).fetchone()[0]
    cims = con.execute("SELECT text, ts FROM marca_entrada WHERE token = ? AND tipus = 'cim' ORDER BY ts DESC LIMIT 30",
                       (p["token"],)).fetchall()
    vot = None
    if cid:
        fila = con.execute("SELECT valor FROM marca_event WHERE clienta_id = ? AND tipus = 'vot' ORDER BY id DESC LIMIT 1",
                           (cid,)).fetchone()
        vot = fila["valor"] if fila else None
    cl = clienta(con, p["marca_id"], cid) if cid else None
    camps = json.loads(p["camps_json"] or "{}") if p["camps_json"] else {}
    regal = p["regal_missatge"] if p["regal_missatge"] and p["regal_clienta"] != cid else None
    return {"marca": m, "c": c, "p": p, "fotos": fotos, "n_fotos": n_fotos, "cims": cims, "vot": vot, "clienta": cl,
            "camps": [(x["nom"], camps.get(x["id"])) for x in c["camps"] if camps.get(x["id"])],
            "regal": regal, "regal_meu": bool(p["regal_missatge"] and cid and p["regal_clienta"] == cid),
            "franges": [f for f in FRANGES if f != "<14"], "generes": GENERES}


# ---------------------------------------------------------------- Dades per a la marca


def _mes(ts: str) -> str:
    return ts[:7]


def mesos(fins: date, n: int = 6) -> list[str]:
    res, d = [], fins.replace(day=1)
    for _ in range(n):
        res.append(d.strftime("%Y-%m"))
        d = (d - timedelta(days=1)).replace(day=1)
    return list(reversed(res))


NOMS_MES = ("gen.", "febr.", "març", "abr.", "maig", "juny", "jul.", "ag.", "set.", "oct.", "nov.", "des.")


def nom_mes(m: str) -> str:
    return f"{NOMS_MES[int(m[5:7]) - 1]} {m[2:4]}"


def resum(con: sqlite3.Connection, marca_id: str, avui: date | None = None) -> dict:
    """Xifres del tauler de la marca: peces, tocs, persones, fotos, vendes i l'històric per mes."""
    avui = avui or date.fromisoformat(ara()[:10])
    ms = mesos(avui, 6)
    inici = ms[0] + "-01"
    pec = {r["estat"]: r["n"] for r in con.execute(
        "SELECT estat, COUNT(*) n FROM marca_peca WHERE marca_id = ? GROUP BY estat", (marca_id,))}
    actives = pec.get("activa", 0) + pec.get("venuda", 0)
    ev = con.execute("SELECT tipus, token, clienta_id, visita, valor, ts FROM marca_event WHERE marca_id = ? AND ts >= ?",
                     (marca_id, inici)).fetchall()
    per_mes = {m: {"tocs": 0, "persones": set(), "fotos": 0, "vendes": 0, "activades": 0, "regals": 0, "import": 0.0}
               for m in ms}
    for e in ev:
        m = per_mes.get(_mes(e["ts"]))
        if m is None:
            continue
        if e["tipus"] == "toc":
            m["tocs"] += 1
            # Persones (estimat): la clienta si s'ha deixat recordar; si no, la peça (una peça, una propietària).
            m["persones"].add(e["clienta_id"] or "p:" + (e["token"] or ""))
        elif e["tipus"] == "foto":
            m["fotos"] += 1
        elif e["tipus"] == "activa":
            m["activades"] += 1
        elif e["tipus"] == "regal_escrit":
            m["regals"] += 1
    for r in con.execute("SELECT venuda, preu_eur FROM marca_peca WHERE marca_id = ? AND estat = 'venuda' AND venuda >= ?",
                         (marca_id, inici)):
        m = per_mes.get(_mes(r["venuda"]))
        if m:
            m["vendes"] += 1
            m["import"] += r["preu_eur"] or 0
    historic = [{"mes": m, "nom": nom_mes(m), "tocs": v["tocs"], "persones": len(v["persones"]), "fotos": v["fotos"],
                 "vendes": v["vendes"], "import": round(v["import"], 2), "activades": v["activades"], "regals": v["regals"]}
                for m, v in per_mes.items()]
    tocades = con.execute("""SELECT COUNT(DISTINCT token) FROM marca_event WHERE marca_id = ? AND tipus = 'toc'""",
                          (marca_id,)).fetchone()[0]
    tocs_total = con.execute("SELECT COUNT(*) FROM marca_event WHERE marca_id = ? AND tipus = 'toc'", (marca_id,)).fetchone()[0]
    persones = con.execute("SELECT COUNT(*) FROM marca_clienta WHERE marca_id = ?", (marca_id,)).fetchone()[0]
    amb_perfil = con.execute("SELECT COUNT(*) FROM marca_clienta WHERE marca_id = ? AND franja_edat IS NOT NULL",
                             (marca_id,)).fetchone()[0]
    fotos_pend = con.execute("SELECT COUNT(*) FROM marca_imatge WHERE marca_id = ? AND tipus = 'clienta' AND estat = 'pendent'",
                             (marca_id,)).fetchone()[0]
    fotos_apr = con.execute("SELECT COUNT(*) FROM marca_imatge WHERE marca_id = ? AND tipus = 'clienta' AND estat = 'aprovada'",
                            (marca_id,)).fetchone()[0]
    mes_actual, mes_abans = historic[-1], historic[-2]
    return {
        "peces": sum(pec.values()), "actives": actives, "venudes": pec.get("venuda", 0), "lliures": pec.get("lliure", 0),
        "tocades": tocades, "pct_tocades": round(100 * tocades / actives) if actives else None,
        "tocs_total": tocs_total, "tocs_per_peca": round(tocs_total / tocades, 1) if tocades else None,
        "persones": persones, "amb_perfil": amb_perfil,
        "pct_perfil": round(100 * amb_perfil / persones) if persones else None,
        "fotos_pendents": fotos_pend, "fotos_aprovades": fotos_apr,
        "historic": historic, "mes": mes_actual, "mes_abans": mes_abans,
        "var_tocs": _var(mes_actual["tocs"], mes_abans["tocs"]),
    }


def _var(a: int, b: int) -> int | None:
    return round(100 * (a - b) / b) if b else None


def per_model(con: sqlite3.Connection, marca_id: str) -> list[dict]:
    files = con.execute("""
        SELECT m.id, m.nom, m.colleccio, m.unitats, m.imatge_id,
               (SELECT COUNT(*) FROM marca_peca p WHERE p.model_id = m.id AND p.estat IN ('activa', 'venuda')) actives,
               (SELECT COUNT(*) FROM marca_peca p WHERE p.model_id = m.id AND p.estat = 'venuda') venudes,
               (SELECT COUNT(*) FROM marca_event e JOIN marca_peca p ON p.token = e.token
                 WHERE p.model_id = m.id AND e.tipus = 'toc') tocs,
               (SELECT COUNT(DISTINCT e.clienta_id) FROM marca_event e JOIN marca_peca p ON p.token = e.token
                 WHERE p.model_id = m.id AND e.tipus = 'toc' AND e.clienta_id IS NOT NULL) persones,
               (SELECT COUNT(*) FROM marca_imatge i JOIN marca_peca p ON p.token = i.token
                 WHERE p.model_id = m.id AND i.tipus = 'clienta') fotos
        FROM marca_model m WHERE m.marca_id = ? AND m.actiu = 1 ORDER BY tocs DESC, m.nom""", (marca_id,)).fetchall()
    return [dict(f) for f in files]


def per_canal(con: sqlite3.Connection, marca_id: str) -> list[dict]:
    files = con.execute("""
        SELECT COALESCE(p.canal, 'altres') canal, COUNT(DISTINCT p.token) peces,
               SUM(CASE WHEN e.tipus = 'toc' THEN 1 ELSE 0 END) tocs
        FROM marca_peca p LEFT JOIN marca_event e ON e.token = p.token
        WHERE p.marca_id = ? AND p.estat IN ('activa', 'venuda') GROUP BY 1 ORDER BY tocs DESC""", (marca_id,)).fetchall()
    return [{"canal": CANALS.get(f["canal"], f["canal"]), "clau": f["canal"], "peces": f["peces"], "tocs": f["tocs"] or 0,
             "per_peca": round((f["tocs"] or 0) / f["peces"], 1) if f["peces"] else 0} for f in files]


def blocs_vistos(con: sqlite3.Connection, marca_id: str) -> list[dict]:
    """Què miren: % de visites que obren cada bloc."""
    visites = con.execute("SELECT COUNT(*) FROM marca_event WHERE marca_id = ? AND tipus = 'toc'", (marca_id,)).fetchone()[0]
    files = con.execute("""SELECT valor, COUNT(DISTINCT COALESCE(visita, id)) n FROM marca_event
                           WHERE marca_id = ? AND tipus = 'bloc' GROUP BY valor ORDER BY n DESC""", (marca_id,)).fetchall()
    return [{"bloc": BLOCS.get(f["valor"], f["valor"]), "clau": f["valor"], "n": f["n"],
             "pct": round(100 * f["n"] / visites) if visites else 0} for f in files if f["valor"] in BLOCS]


def votacio(con: sqlite3.Connection, marca_id: str) -> list[dict]:
    """Un vot per persona (l'últim)."""
    files = con.execute("""SELECT valor, COUNT(*) n FROM (
                             SELECT COALESCE(clienta_id, visita, id) qui, valor, MAX(id) FROM marca_event
                             WHERE marca_id = ? AND tipus = 'vot' GROUP BY qui) GROUP BY valor ORDER BY n DESC""",
                        (marca_id,)).fetchall()
    total = sum(f["n"] for f in files)
    return [{"opcio": f["valor"], "n": f["n"], "pct": round(100 * f["n"] / total) if total else 0} for f in files]


def clientes(con: sqlite3.Connection, marca_id: str, limit: int = 200) -> list[dict]:
    files = con.execute("""
        SELECT c.*,
          (SELECT COUNT(*) FROM marca_event e WHERE e.clienta_id = c.id AND e.tipus = 'toc') tocs,
          (SELECT COUNT(DISTINCT e.token) FROM marca_event e WHERE e.clienta_id = c.id AND e.tipus = 'toc') peces,
          (SELECT COUNT(*) FROM marca_imatge i WHERE i.clienta_id = c.id) fotos,
          (SELECT COUNT(*) FROM marca_imatge i WHERE i.clienta_id = c.id AND i.estat = 'aprovada') fotos_ok,
          (SELECT MAX(ts) FROM marca_event e WHERE e.clienta_id = c.id) darrer
        FROM marca_clienta c WHERE c.marca_id = ? ORDER BY fotos DESC, tocs DESC LIMIT ?""", (marca_id, limit)).fetchall()
    res = []
    for f in files:
        d = dict(f)
        d["codi"] = codi_clienta(f["id"])
        d["fidelitat"] = d["fotos"] * 3 + d["tocs"] + d["peces"] * 2
        res.append(d)
    res.sort(key=lambda x: -x["fidelitat"])
    return res


def fidels_per_mes(con: sqlite3.Connection, marca_id: str, ms: list[str]) -> list[dict]:
    """Fotos proposades per clienta i mes: qui són les més fidels."""
    files = con.execute("""SELECT clienta_id, substr(ts, 1, 7) mes, COUNT(*) n FROM marca_imatge
                           WHERE marca_id = ? AND tipus = 'clienta' AND clienta_id IS NOT NULL AND substr(ts, 1, 7) >= ?
                           GROUP BY 1, 2""", (marca_id, ms[0])).fetchall()
    per = defaultdict(lambda: {m: 0 for m in ms})
    for f in files:
        if f["mes"] in ms:
            per[f["clienta_id"]][f["mes"]] = f["n"]
    res = []
    for cid, d in per.items():
        cl = clienta(con, marca_id, cid)
        res.append({"id": cid, "codi": codi_clienta(cid), "alies": cl["alies"] if cl else None,
                    "mesos": [d[m] for m in ms], "total": sum(d.values())})
    res.sort(key=lambda x: -x["total"])
    return res[:15]


def perfil_clienta(con: sqlite3.Connection, marca_id: str, cid: str) -> dict | None:
    cl = clienta(con, marca_id, cid)
    if cl is None:
        return None
    ev = con.execute("""SELECT e.tipus, e.valor, e.ts, e.token, m.nom model FROM marca_event e
                        LEFT JOIN marca_peca p ON p.token = e.token LEFT JOIN marca_model m ON m.id = p.model_id
                        WHERE e.clienta_id = ? ORDER BY e.ts DESC LIMIT 200""", (cid,)).fetchall()
    fotos = con.execute("SELECT id, estat, text, ts FROM marca_imatge WHERE clienta_id = ? ORDER BY id DESC", (cid,)).fetchall()
    models_t = Counter(e["model"] for e in ev if e["tipus"] == "toc" and e["model"])
    blocs = Counter(e["valor"] for e in ev if e["tipus"] == "bloc")
    tocs = [e for e in ev if e["tipus"] == "toc"]
    return {"c": cl, "codi": codi_clienta(cid), "events": ev, "fotos": fotos, "tocs": len(tocs),
            "peces": len({e["token"] for e in tocs}), "models": models_t.most_common(5),
            "blocs": [(BLOCS.get(b, b), n) for b, n in blocs.most_common(5)],
            "primer": min((e["ts"] for e in ev), default=None), "darrer": max((e["ts"] for e in ev), default=None),
            "vot": next((e["valor"] for e in ev if e["tipus"] == "vot"), None),
            "cims": [e for e in ev if e["tipus"] == "cim"]}


def dia_i_hora(con: sqlite3.Connection, marca_id: str) -> dict:
    dies = Counter()
    hores = Counter()
    for r in con.execute("SELECT ts FROM marca_event WHERE marca_id = ? AND tipus = 'toc'", (marca_id,)):
        try:
            d = datetime.fromisoformat(r["ts"][:19])
        except ValueError:
            continue
        dies[d.weekday()] += 1
        hores[d.hour] += 1
    return {"dies": [dies.get(i, 0) for i in range(7)], "hores": hores}


DIES = ("dilluns", "dimarts", "dimecres", "dijous", "divendres", "dissabte", "diumenge")


def recomanacions(con: sqlite3.Connection, marca_id: str, r: dict | None = None) -> list[dict]:
    """Recomanacions personalitzades a partir de l'històric de la marca (regles simples i explicables)."""
    r = r or resum(con, marca_id)
    cfg = config(con, marca_id)
    rec = []

    def afegeix(titol, text, prioritat):
        rec.append({"titol": titol, "text": text, "prioritat": prioritat})

    if r["actives"] == 0:
        afegeix("Activa les primeres peces", "Encara no hi ha cap peça activada. Activa'n unes quantes per començar a rebre dades.", 1)
        return rec
    if r["fotos_pendents"]:
        afegeix(f"Tens {r['fotos_pendents']} fotos per revisar",
                "Aprova-les perquè surtin a la pàgina de la peça: és el contingut que més anima els altres clients.", 1)
    mods = per_model(con, marca_id)
    amb_tocs = [m for m in mods if m["tocs"]]
    if amb_tocs:
        top = amb_tocs[0]
        if top["fotos"] <= 1 and top["tocs"] >= 10:
            afegeix(f"Demana fotos de «{top['nom']}»",
                    f"És el model que més es toca ({top['tocs']} tocs) però gairebé no té fotos. Un story demanant-les "
                    "pot omplir-ne l'àlbum.", 2)
        if len(amb_tocs) >= 2:
            afegeix(f"«{top['nom']}» és el que més interessa",
                    f"{top['tocs']} tocs de {top['persones']} persones diferents. Tenen-ho en compte per al proper drop.", 3)
    canals = [c for c in per_canal(con, marca_id) if c["peces"] >= 3]
    if len(canals) >= 2:
        millor = max(canals, key=lambda c: c["per_peca"])
        pitjor = min(canals, key=lambda c: c["per_peca"])
        if millor["per_peca"] >= 1.5 * max(pitjor["per_peca"], 0.1):
            afegeix(f"{millor['canal']} és el canal que més enganxa",
                    f"Les peces venudes per {millor['canal']} es toquen {str(millor['per_peca']).replace('.', ',')} cops "
                    f"de mitjana, davant de {str(pitjor['per_peca']).replace('.', ',')} per {pitjor['canal']}.", 2)
    if r["pct_tocades"] is not None and r["pct_tocades"] < 50 and r["actives"] >= 10:
        afegeix("Moltes peces no s'han tocat mai",
                f"Només el {r['pct_tocades']} % de les peces s'ha tocat alguna vegada. Explica a qui compra que pot "
                "tocar l'etiqueta amb el mòbil (una targeta dins el paquet o un story ajuden).", 1)
    if r["var_tocs"] is not None and r["var_tocs"] <= -25:
        afegeix("Aquest mes hi ha menys tocs",
                f"Els tocs han baixat un {abs(r['var_tocs'])} % respecte al mes passat. Un contingut nou a la pàgina "
                "(votació, història) dona motius per tornar-hi.", 2)
    elif r["var_tocs"] is not None and r["var_tocs"] >= 25:
        afegeix("Els tocs pugen", f"Un {r['var_tocs']} % més que el mes passat. Bon moment per llançar la votació o un drop.", 3)
    if r["persones"] >= 5 and (r["pct_perfil"] or 0) < 30:
        afegeix("Pocs clients diuen qui són",
                f"Només el {r['pct_perfil'] or 0} % deixa l'edat o la zona. Ofereix alguna cosa a canvi (un sorteig, "
                "accés primer al drop) per conèixer-los millor.", 3)
    fid = clientes(con, marca_id, 50)
    fidels = [c for c in fid if c["fotos"] >= 2]
    if fidels:
        noms = ", ".join(c["alies"] or c["codi"] for c in fidels[:3])
        afegeix("Cuida els clients més fidels",
                f"{noms} són els que més fotos proposen. Un detall (descompte, accés primer) els converteix en ambaixadors.", 2)
    vots = votacio(con, marca_id)
    if vots and sum(v["n"] for v in vots) >= 10:
        afegeix(f"La votació diu «{vots[0]['opcio']}»",
                f"{vots[0]['pct']} % dels vots ({sum(v['n'] for v in vots)} en total). És una bona pista per al proper drop.", 2)
    elif cfg["blocs"].get("votacio") and not cfg["votacio"]["opcions"]:
        afegeix("Posa opcions a la votació", "La votació està activada però no té opcions. Afegeix-les a «El meu espai».", 2)
    blocs = blocs_vistos(con, marca_id)
    if blocs:
        b = blocs[0]
        afegeix(f"El que més miren és «{b['bloc']}»", f"Ho obre el {b['pct']} % de les visites. Posa-ho ben amunt a la pàgina.", 3)
    dh = dia_i_hora(con, marca_id)
    if sum(dh["dies"]) >= 30:
        i = max(range(7), key=lambda k: dh["dies"][k])
        hora = dh["hores"].most_common(1)[0][0] if dh["hores"] else None
        afegeix(f"El {DIES[i]} és el dia amb més tocs",
                f"Publica a Instagram el {DIES[i]}" + (f" cap a les {hora} h" if hora is not None else "") +
                ": és quan els teus clients miren les peces.", 3)
    rec.sort(key=lambda x: x["prioritat"])
    return rec[:8]


# ---------------------------------------------------------------- Cervell de Hebra (totes les marques)


def cervell(con: sqlite3.Connection, amb_prova: bool = False, avui: date | None = None) -> dict:
    avui = avui or date.fromisoformat(ara()[:10])
    ms = mesos(avui, 6)
    marques = con.execute("SELECT * FROM marca WHERE (? OR prova = 0) ORDER BY nom", (int(amb_prova),)).fetchall()
    files, glob = [], Counter()
    hist = {m: Counter() for m in ms}
    setmanes = Counter()
    peces_venudes = 0
    for mq in marques:
        r = resum(con, mq["id"], avui)
        bl = {b["clau"]: b["pct"] for b in blocs_vistos(con, mq["id"])}
        canals = per_canal(con, mq["id"])
        files.append({"id": mq["id"], "nom": mq["nom"], "prova": mq["prova"], "r": r,
                      "historia": bl.get("historia"), "canal": canals[0]["canal"] if canals else None})
        for k in ("actives", "tocades", "tocs_total", "persones", "amb_perfil", "fotos_aprovades", "venudes"):
            glob[k] += r[k] or 0
        for h in r["historic"]:
            for k in ("tocs", "persones", "fotos", "vendes", "activades"):
                hist[h["mes"]][k] += h[k]
        # Ús després de la compra: setmanes entre la venda (o activació) i cada toc.
        for e in con.execute("""SELECT e.ts, COALESCE(p.venuda, p.activada) base FROM marca_event e
                                JOIN marca_peca p ON p.token = e.token
                                WHERE e.marca_id = ? AND e.tipus = 'toc' AND COALESCE(p.venuda, p.activada) IS NOT NULL""",
                             (mq["id"],)):
            try:
                dies = (datetime.fromisoformat(e["ts"][:19]) - datetime.fromisoformat(e["base"][:19])).days
            except ValueError:
                continue
            if dies >= 0:
                setmanes[min(dies // 7, 11)] += 1
        peces_venudes += r["venudes"]
    tocs_set = [setmanes.get(i, 0) for i in range(12)]
    base = tocs_set[0] or 1
    return {
        "marques": files, "global": glob, "mesos": [{"mes": m, "nom": nom_mes(m), **hist[m]} for m in ms],
        "pct_tocades": round(100 * glob["tocades"] / glob["actives"]) if glob["actives"] else None,
        "pct_perfil": round(100 * glob["amb_perfil"] / glob["persones"]) if glob["persones"] else None,
        "setmanes": [round(100 * v / base) for v in tocs_set], "setmanes_n": tocs_set,
        "qualitat": qualitat(con, [m["id"] for m in marques]),
        "perfils": perfils_globals(con, [m["id"] for m in marques]),
    }


def qualitat(con: sqlite3.Connection, ids: list[str]) -> dict:
    if not ids:
        return {}
    ph = ",".join("?" * len(ids))
    q = lambda sql: con.execute(sql.replace("{ids}", ph), ids).fetchone()[0]  # noqa: E731
    return {
        "events": q("SELECT COUNT(*) FROM marca_event WHERE marca_id IN ({ids})"),
        "tocs_sense_persona": q("SELECT COUNT(*) FROM marca_event WHERE marca_id IN ({ids}) AND tipus = 'toc' AND clienta_id IS NULL"),
        "fotos_rebutjades": q("SELECT COUNT(*) FROM marca_imatge WHERE marca_id IN ({ids}) AND tipus = 'clienta' AND estat = 'rebutjada'"),
        "fotos_pendents": q("SELECT COUNT(*) FROM marca_imatge WHERE marca_id IN ({ids}) AND tipus = 'clienta' AND estat = 'pendent'"),
        "activades_sense_model": q("SELECT COUNT(*) FROM marca_peca WHERE marca_id IN ({ids}) AND estat != 'lliure' AND model_id IS NULL"),
        "lliures": q("SELECT COUNT(*) FROM marca_peca WHERE marca_id IN ({ids}) AND estat = 'lliure'"),
    }


def perfils_globals(con: sqlite3.Connection, ids: list[str]) -> dict:
    if not ids:
        return {"edat": [], "genere": [], "zona": []}
    ph = ",".join("?" * len(ids))
    res = {}
    for camp in ("franja_edat", "genere", "zona"):
        files = con.execute(f"""SELECT {camp} v, COUNT(*) n FROM marca_clienta WHERE marca_id IN ({ph})
                                AND {camp} IS NOT NULL AND {camp} != 'no' GROUP BY 1 ORDER BY n DESC LIMIT 8""", ids).fetchall()
        res[camp] = [(f["v"], f["n"]) for f in files]
    return res


def exporta_csv(con: sqlite3.Connection, amb_prova: bool = False) -> str:
    """Tots els esdeveniments de totes les marques, nets i pseudonimitzats (per a anàlisi o inversors)."""
    import csv
    import hashlib
    import io
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(["marca", "data", "accio", "detall", "disseny", "colleccio", "canal", "peca", "client", "edat",
                "genere", "zona"])
    for r in con.execute("""
            SELECT e.marca_id, e.ts, e.tipus, e.valor, m.nom model, m.colleccio, p.canal, e.token, e.clienta_id,
                   c.franja_edat, c.genere, c.zona
            FROM marca_event e JOIN marca mq ON mq.id = e.marca_id
            LEFT JOIN marca_peca p ON p.token = e.token LEFT JOIN marca_model m ON m.id = p.model_id
            LEFT JOIN marca_clienta c ON c.id = e.clienta_id
            WHERE (? OR mq.prova = 0) ORDER BY e.ts""", (int(amb_prova),)):
        pseud = lambda x: hashlib.sha256(x.encode()).hexdigest()[:10] if x else ""  # noqa: E731
        valor = r["valor"] if r["tipus"] not in ("cim", "reparacio") else ""  # text lliure fora
        w.writerow([r["marca_id"], r["ts"], r["tipus"], valor, r["model"] or "", r["colleccio"] or "", r["canal"] or "",
                    pseud(r["token"]), pseud(r["clienta_id"]), r["franja_edat"] or "", r["genere"] or "", r["zona"] or ""])
    return out.getvalue()


# ---------------------------------------------------------------- Dades de prova (per veure el tauler ple)


def omple_prova(con: sqlite3.Connection, marca_id: str = "prova-hebra", llavor: int = 7, avui: date | None = None) -> str:
    """Una marca de prova amb 6 mesos d'activitat simulada (no compta al cervell: `prova = 1`)."""
    import random
    rnd = random.Random(llavor)
    avui = avui or date.fromisoformat(ara()[:10])
    existent = marca(con, marca_id)
    if existent and not existent["prova"]:
        # Mai barrejar dades simulades amb una marca real (Briss, Nòmada...).
        raise ValueError("Aquesta marca és real: les dades de prova només van a una marca de prova")
    if not existent:
        crea_marca(con, marca_id, "Marca de prova", {
            "colors": {"principal": "#C2185B", "fons": "#FDF3F7", "text": "#2A2627"},
            "eslogan": "Peces fetes a mà, en sèries numerades",
            "blocs": {b: True for b in BLOCS},
            "votacio": {"pregunta": "Quin vols al proper drop?", "opcions": ["Ratlles blanques", "Verd bosc", "Estrelles"]},
        }, prova=True)
    # Models amb foto real de producte (dades/fotos-prova): la demo mai ensenya requadres buits ni colors plans.
    noms = [("Camisa de lli", "Primavera 2026", 30, "CL-24-NAT", "100 % lli. Rentar a 30 °C."),
            ("Jersei de llana merino", "Hivern 2026", 30, "JM-24-GRF", "100 % llana merino. Rentar a mà."),
            ("Faldilla de llana", "Hivern 2026", 40, "FL-25-GRS", "80 % llana, 20 % poliamida. Rentar a 30 °C."),
            ("Vestit de viscosa", "Edició fira", 20, "VV-26-VRD", "100 % viscosa. Rentar a 30 °C.")]
    mids = []
    for n, c, u, foto, compo in noms:
        mid = desa_model(con, marca_id, n, c, u, historia="Cosit a mà, en una sèrie numerada.", composicio=compo)
        dades_foto = _foto_prova(foto)
        if dades_foto:
            con.execute("UPDATE marca_model SET imatge_id = ? WHERE id = ?",
                        (desa_imatge_marca(con, marca_id, "model", dades_foto), mid))
        mids.append(mid)
    clientes_ids = [nova_clienta(con, marca_id) for _ in range(60)]
    for cid in clientes_ids[:30]:
        desa_perfil(con, marca_id, cid, rnd.choice(["18-24", "25-34", "25-34", "35-44", "45-54"]),
                    rnd.choice(["dona", "dona", "dona", "home", "no"]), rnd.choice(["Baqueira", "La Molina", "Masella",
                                                                                     "Barcelona", "Lleida"]))
    pes_model = [5, 3, 4, 2]
    numeros = [0] * len(mids)  # numeració per model («12 de 30»), mai per sobre de les unitats del drop
    for i in range(120):
        mi = rnd.choices(range(4), pes_model)[0]
        if numeros[mi] >= noms[mi][2]:
            mi = min(range(len(mids)), key=lambda k: numeros[k] / noms[k][2])
        numeros[mi] += 1
        t = nova_peca(con, marca_id, "lot" if i % 2 else "demanda")
        dies_enrere = rnd.randint(5, 175)
        quan = datetime.combine(avui - timedelta(days=dies_enrere), datetime.min.time()) + timedelta(hours=rnd.randint(9, 21))
        canal = rnd.choices(["instagram", "fira", "botiga", "web"], [6, 2, 2, 1])[0]
        con.execute("UPDATE marca_peca SET model_id = ?, numero = ?, canal = ?, estat = 'activa', activada = ? WHERE token = ?",
                    (mids[mi], numeros[mi], canal, quan.isoformat(timespec="seconds"), t))
        registra(con, marca_id, "activa", token=t, valor=canal, ts=quan.isoformat(timespec="seconds"))
        if rnd.random() < 0.8:
            venda = quan + timedelta(days=rnd.randint(0, 4))
            if venda.date() <= avui:
                con.execute("UPDATE marca_peca SET estat = 'venuda', venuda = ?, preu_eur = ? WHERE token = ?",
                            (venda.isoformat(timespec="seconds"), rnd.choice([25.0, 28.0, 32.0]), t))
                dona = clientes_ids[rnd.randrange(len(clientes_ids))] if rnd.random() < 0.7 else None
                n_tocs = rnd.choices([0, 1, 2, 4, 7, 12], [2, 4, 3, 2, 1, 1])[0] * (2 if canal == "instagram" else 1)
                for k in range(n_tocs):
                    tt = venda + timedelta(days=int(rnd.expovariate(1 / 18)), hours=rnd.randint(0, 5))
                    if tt.date() > avui:
                        continue
                    vis = secrets.token_urlsafe(8)
                    registra(con, marca_id, "toc", token=t, clienta_id=dona, visita=vis, ts=tt.isoformat(timespec="seconds"))
                    for b, p in (("historia", 0.6), ("album", 0.45), ("composicio", 0.25), ("votacio", 0.3)):
                        if rnd.random() < p:
                            registra(con, marca_id, "bloc", token=t, clienta_id=dona, visita=vis, valor=b,
                                     ts=tt.isoformat(timespec="seconds"))
                    if dona and rnd.random() < 0.12:
                        foto = _png_prova(rnd, noms[mi][3])
                        con.execute("""INSERT INTO marca_imatge (marca_id, tipus, token, clienta_id, estat, dades, mime, ts)
                                       VALUES (?, 'clienta', ?, ?, ?, ?, ?, ?)""",
                                    (marca_id, t, dona, rnd.choice(["aprovada", "aprovada", "pendent", "rebutjada"]),
                                     foto, "image/jpeg" if foto[:2] == b"\xff\xd8" else "image/png",
                                     tt.isoformat(timespec="seconds")))
                        registra(con, marca_id, "foto", token=t, clienta_id=dona, ts=tt.isoformat(timespec="seconds"))
                    if dona and rnd.random() < 0.15:
                        registra(con, marca_id, "vot", token=t, clienta_id=dona,
                                 valor=rnd.choices(["Ratlles blanques", "Verd bosc", "Estrelles"], [5, 3, 2])[0],
                                 ts=tt.isoformat(timespec="seconds"))
                if rnd.random() < 0.1:
                    con.execute("UPDATE marca_peca SET regal_missatge = ? WHERE token = ?", ("Per a les baixades més fredes!", t))
                    registra(con, marca_id, "regal_escrit", token=t, ts=venda.isoformat(timespec="seconds"))
    con.commit()
    return marca_id


def refes_prova(con: sqlite3.Connection, marca_id: str = "prova-hebra") -> str:
    """Torna a generar les dades d'una marca de prova (p. ex. després d'una millora de les dades de prova).
    Conserva la marca, la configuració i els accessos; mai toca una marca real."""
    m = marca(con, marca_id)
    if m is None:
        return omple_prova(con, marca_id)
    if not m["prova"]:
        raise ValueError("Aquesta marca és real: només es poden refer les dades d'una marca de prova")
    cfg = json.loads(m["config_json"] or "{}")
    if cfg.get("eslogan") == "Dades simulades per veure com queda el tauler":  # text antic, es veia a la pàgina
        cfg["eslogan"] = "Peces fetes a mà, en sèries numerades"
        con.execute("UPDATE marca SET config_json = ? WHERE id = ?", (json.dumps(cfg, ensure_ascii=False), marca_id))
    for taula in ("marca_landing_imatge", "marca_landing", "marca_material", "marca_encarrec", "marca_entrada",
                  "marca_event", "marca_imatge", "marca_peca", "marca_clienta", "marca_model"):
        con.execute(f"DELETE FROM {taula} WHERE marca_id = ?", (marca_id,))  # noqa: S608 (noms fixos)
    con.commit()
    return omple_prova(con, marca_id)


def _foto_prova(codi: str) -> bytes | None:
    """Foto de producte de les dades de prova (no és de cap marca real)."""
    f = Path(__file__).resolve().parent.parent / "dades" / "fotos-prova" / f"{codi}.jpg"
    return f.read_bytes() if f.exists() else None


def _png_prova(rnd, codi: str = "") -> bytes:
    """Foto de prova per a l'àlbum: un retall a l'atzar de la foto del model (sense cap persona).
    Si no hi ha la foto, un quadrat de color pla."""
    import io
    from PIL import Image
    b = io.BytesIO()
    dades = _foto_prova(codi) if codi else None
    if dades:
        im = Image.open(io.BytesIO(dades)).convert("RGB")
        w, h = im.size
        z = rnd.uniform(0.55, 0.85)
        cw, ch = int(w * z), int(w * z * 1.25) if w * z * 1.25 <= h else h
        x, y = rnd.randint(0, w - cw), rnd.randint(0, max(0, h - ch))
        im.crop((x, y, x + cw, y + ch)).resize((480, 600)).save(b, "JPEG", quality=80)
        return b.getvalue()
    Image.new("RGB", (60, 80), rnd.choice([(246, 211, 225), (222, 220, 219), (240, 169, 200), (233, 198, 214)])).save(b, "PNG")
    return b.getvalue()


# ---------------------------------------------------------------- Textos de la pàgina de la peça (clienta)

_T = {
    "peca": ("Peça", "Pieza", "Piece", "Pièce"),
    "de": ("de", "de", "of", "sur"),
    "regal_titol": ("Algú t'ha deixat un missatge", "Alguien te ha dejado un mensaje", "Someone left you a message",
                    "Quelqu'un t'a laissé un message"),
    "regal_es": ("És un regal?", "¿Es un regalo?", "Is it a gift?", "C'est un cadeau ?"),
    "regal_text": ("Deixa-hi un missatge. Es veurà quan la persona que la rebi toqui l'etiqueta.",
                   "Deja un mensaje. Se verá cuando la persona que lo reciba toque la etiqueta.",
                   "Leave a message. It will show when the person who gets it taps the tag.",
                   "Laisse un message. Il s'affichera quand la personne qui le reçoit touchera l'étiquette."),
    "regal_meu": ("Has deixat un missatge de regal. Només el veurà qui rebi la peça.",
                  "Has dejado un mensaje de regalo. Solo lo verá quien reciba la pieza.",
                  "You left a gift message. Only the person who receives it will see it.",
                  "Tu as laissé un message cadeau. Seule la personne qui le reçoit le verra."),
    "desa": ("Desa", "Guardar", "Save", "Enregistrer"),
    "historia": ("La nostra història", "Nuestra historia", "Our story", "Notre histoire"),
    "album": ("Com la porten", "Cómo la llevan", "How people wear it", "Comment elles la portent"),
    "fotos": ("fotos", "fotos", "photos", "photos"),
    "puja_foto": ("Puja la teva foto", "Sube tu foto", "Upload your photo", "Ajoute ta photo"),
    "puja_text": ("La marca la revisa abans de publicar-la aquí.", "La marca la revisa antes de publicarla aquí.",
                  "The brand reviews it before it appears here.", "La marque la vérifie avant de la publier ici."),
    "envia": ("Envia", "Enviar", "Send", "Envoyer"),
    "votacio": ("Vota", "Vota", "Vote", "Vote"),
    "has_votat": ("Has votat", "Has votado", "You voted", "Tu as voté"),
    "quadern": ("El teu quadern de cims", "Tu cuaderno de cumbres", "Your summit log", "Ton carnet de sommets"),
    "afegeix_cim": ("Afegeix un cim o un refugi", "Añade una cumbre o un refugio", "Add a summit or a hut",
                    "Ajoute un sommet ou un refuge"),
    "reparacio": ("Demana una reparació", "Pide una reparación", "Ask for a repair", "Demande une réparation"),
    "reparacio_text": ("Explica què li passa. La marca et respondrà.", "Explica qué le pasa. La marca te responderá.",
                       "Tell us what's wrong. The brand will get back to you.",
                       "Explique le problème. La marque te répondra."),
    "on_trobar": ("On la pots trobar", "Dónde encontrarla", "Where to find it", "Où la trouver"),
    "composicio": ("Composició i cura", "Composición y cuidado", "Composition and care", "Composition et entretien"),
    "perfil": ("Ens ajudes a conèixer-te?", "¿Nos ayudas a conocerte?", "Help us get to know you?",
               "Tu nous aides à te connaître ?"),
    "opcional": ("opcional", "opcional", "optional", "facultatif"),
    "edat": ("Edat", "Edad", "Age", "Âge"),
    "genere": ("Gènere", "Género", "Gender", "Genre"),
    "zona": ("On vius o on esquies", "Dónde vives o esquías", "Where you live or ski", "Où tu vis ou skies"),
    "alies": ("Com vols que et diguem", "Cómo quieres que te llamemos", "What should we call you",
              "Comment veux-tu qu'on t'appelle"),
    "no_dir": ("Prefereixo no dir-ho", "Prefiero no decirlo", "Prefer not to say", "Je préfère ne pas le dire"),
    "dona": ("Dona", "Mujer", "Woman", "Femme"), "home": ("Home", "Hombre", "Man", "Homme"),
    "altre": ("Altre", "Otro", "Other", "Autre"),
    "recorda_titol": ("Vols que aquesta peça et recordi?", "¿Quieres que esta pieza te recuerde?",
                      "Want this piece to remember you?", "Tu veux que cette pièce se souvienne de toi ?"),
    "recorda_text": ("Guardem un codi a l'atzar en aquest mòbil per al teu àlbum, vots i quadern. Sense nom ni correu.",
                     "Guardamos un código aleatorio en este móvil para tu álbum, votos y cuaderno. Sin nombre ni correo.",
                     "We keep a random code on this phone for your album, votes and log. No name or email.",
                     "Nous gardons un code aléatoire sur ce téléphone pour ton album, tes votes et ton carnet. Sans nom ni e-mail."),
    "recorda_si": ("Sí, recorda'm", "Sí, recuérdame", "Yes, remember me", "Oui, souviens-toi de moi"),
    "voluntari": ("En enviar-ho acceptes que guardem un codi a l'atzar en aquest mòbil (sense nom ni correu).",
                  "Al enviarlo aceptas que guardemos un código aleatorio en este móvil (sin nombre ni correo).",
                  "By sending it you accept that we keep a random code on this phone (no name or email).",
                  "En l'envoyant tu acceptes que nous gardions un code aléatoire sur ce téléphone (sans nom ni e-mail)."),
    "oblida": ("Esborra les meves dades", "Borrar mis datos", "Delete my data", "Effacer mes données"),
    "gracies": ("Gràcies!", "¡Gracias!", "Thank you!", "Merci !"),
    "privacitat": ("Privacitat", "Privacidad", "Privacy", "Confidentialité"),
    "amb": ("amb", "con", "with", "avec"),
    "de_la_marca": ("Ets de la marca: els teus tocs no compten a les dades.",
                    "Eres de la marca: tus toques no cuentan en los datos.",
                    "You're on the brand team: your taps don't count in the data.",
                    "Tu fais partie de la marque : tes touches ne comptent pas."),
}
_I = {"ca": 0, "es": 1, "en": 2, "fr": 3}


def textos(idioma: str) -> dict:
    i = _I.get(idioma, 0)
    return {k: v[i] for k, v in _T.items()}


def tria_idioma(lang: str | None, accept: str | None, oferts: list[str]) -> str:
    if lang in oferts:
        return lang
    for part in (accept or "").split(","):
        codi = part.split(";")[0].strip()[:2].lower()
        if codi in oferts:
            return codi
    return oferts[0] if oferts else "ca"


def primers_passos(con: sqlite3.Connection, marca_id: str) -> dict:
    """Guia del primer dia (auditoria 31-12-2026): què ha de fer una marca nova perquè la seva pàgina
    sigui bonica i comencin a arribar dades. Cada pas sap si ja està fet."""
    c = config(con, marca_id)
    n_models = con.execute("SELECT COUNT(*) FROM marca_model WHERE marca_id = ? AND actiu = 1", (marca_id,)).fetchone()[0]
    amb_foto = con.execute("SELECT COUNT(*) FROM marca_model WHERE marca_id = ? AND actiu = 1 AND imatge_id IS NOT NULL",
                           (marca_id,)).fetchone()[0]
    activa = con.execute("""SELECT token FROM marca_peca WHERE marca_id = ? AND estat IN ('activa', 'venuda')
                            ORDER BY activada DESC LIMIT 1""", (marca_id,)).fetchone()
    passos = [
        {"clau": "aparenca", "titol": "Posa-hi el logo i els colors", "fet": bool(c.get("logo_id")),
         "text": "És el primer que veuran les vostres clients en tocar l'etiqueta.", "enllac": f"/m/{marca_id}/espai"},
        {"clau": "historia", "titol": "Explica la vostra història", "fet": bool((c.get("historia") or "").strip()),
         "text": "Dues o tres frases: qui sou, on feu les peces i per què. És la part que més es llegeix.",
         "enllac": f"/m/{marca_id}/espai"},
        {"clau": "model", "titol": "Crea el primer model amb foto", "fet": amb_foto > 0,
         "text": ("Ja teniu models, però cap amb foto: una peça sense foto es veu buida." if n_models
                  else "El nom, la col·lecció i una bona foto de la peça."), "enllac": f"/m/{marca_id}/peces"},
        {"clau": "activa", "titol": "Activa la primera peça", "fet": activa is not None,
         "text": "Grava l'etiqueta i lliga-la a un model. A partir d'aquí, cada toc compta.",
         "enllac": f"/m/{marca_id}/activar"},
    ]
    fets = sum(p["fet"] for p in passos)
    return {"passos": passos, "fets": fets, "total": len(passos), "acabat": fets == len(passos),
            "veure": f"/t/{activa['token']}" if activa else None}
