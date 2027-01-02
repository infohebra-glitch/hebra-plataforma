"""Eines d'administració per posar en marxa una botiga real.

  python -m hebra.admin botiga  desplegament/botiga.example.json
  python -m hebra.admin cataleg cataleg.csv          # variants de la marca (un GTIN per fila)
  python -m hebra.admin origen  origen.json          # fitxa d'origen (format hebra-origen/0.2)
  python -m hebra.admin etiquetes etiquetes.csv --botiga BCN-01 --url https://plataforma... --sortida nfc.csv
  python -m hebra.admin control --botiga BCN-01 --inici 2026-11-23 --setmanes 6
  python -m hebra.admin processa --botiga BCN-01
  python -m hebra.admin usuari --correu anna@marca.cat --nom Anna --rol marca          # demana la contrasenya
  python -m hebra.admin usuari --correu bcn@marca.cat --nom "Botiga BCN" --rol botiga --botiga BCN-01
  python -m hebra.admin estoc estoc.csv              # botiga,gtin,unitats
  python -m hebra.admin shopify --botiga BCN-01      # sincronitza comandes i estoc (només lectura)
  python -m hebra.admin retencio                     # esborra lectures/sensors antics i anonimitza la fitxa NFC (HEBRA_RETENCIO_*)
  python -m hebra.admin copia                        # còpia de seguretat comprovada (i enviada fora si HEBRA_COPIES_DESTI)
  python -m hebra.admin copies                       # llista les còpies locals
  python -m hebra.admin restaura FITXER.db.gz        # restaura una còpia (atureu abans hebra-web)
  python -m hebra.admin prova-restauracio            # simulacre de restauració de la darrera còpia (no toca res)
  python -m hebra.admin demo-enllacos --botiga PROVA-01 --url https://plataforma.hebraia.com   # enllaços NFC per a la demo
  python -m hebra.admin demo-directe --botiga PROVA-01 --cabina 1 --minuts 3   # cabina ocupada en directe, sense lector
  python -m hebra.admin nfc-protegeix --model PH4012-166 --uid 04A1B2C3D4E5F6 --url https://plataforma.hebraia.com
                                         # associa un xip NTAG 424 DNA a la peça i dona les claus per gravar-lo
  python -m hebra.admin nfc-prova --model PH4012-166 --url https://plataforma.hebraia.com
                                         # enllaç signat com el d'un toc real (demo de «Peça original verificada»)

Formats CSV (capçalera obligatòria, separador coma o punt i coma):
  cataleg.csv:   gtin,model,color,talla,categoria,preu
  etiquetes.csv: epc,gtin     (epc en hex, com el llegeix el lector; gtin opcional si l'EPC és SGTIN-96)
"""

import argparse
import csv
import getpass
import io
import json
import os
import secrets
import sqlite3
import sys
from datetime import date
from pathlib import Path

from . import alertes, auth, autenticitat, benvinguda, cataleg, control, copies, db, demo_directe, demo_peca, estoc, proves, retencio, shopify, vendes
from .integracions import ErrorIntegracio
from .integracions import motor as integracions_motor
from . import epc as epc_mod
from .config import carrega


def _llegeix_csv(ruta: str) -> list[dict]:
    return _llegeix_text_csv(Path(ruta).read_text(encoding="utf-8-sig"))


def _llegeix_text_csv(text: str) -> list[dict]:
    sep = ";" if text[:2048].count(";") > text[:2048].count(",") else ","
    return [{k.strip().lower(): (v or "").strip() for k, v in fila.items()}
            for fila in csv.DictReader(io.StringIO(text), delimiter=sep)]


def botiga(con: sqlite3.Connection, ruta: str) -> str:
    """Dona d'alta (o actualitza) una botiga amb les cabines i antenes d'un JSON."""
    d = json.loads(Path(ruta).read_text(encoding="utf-8"))
    con.execute("""INSERT INTO botiga (id, nom, nivell, zona_horaria) VALUES (?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET nom=excluded.nom, nivell=excluded.nivell,
                   zona_horaria=excluded.zona_horaria""",
                (d["id"], d["nom"], d.get("nivell", "cabina"), d.get("zona_horaria", "Europe/Madrid")))
    for c in d["cabines"]:
        con.execute("""INSERT INTO cabina (id, botiga_id, nom, veines) VALUES (?, ?, ?, ?)
                       ON CONFLICT(id) DO UPDATE SET nom=excluded.nom, veines=excluded.veines""",
                    (c["id"], d["id"], c["nom"], ",".join(c.get("veines", []))))
        for a in c["antenes"]:
            con.execute("""INSERT INTO antena (id, cabina_id, port, llindar_rssi) VALUES (?, ?, ?, ?)
                           ON CONFLICT(id) DO UPDATE SET cabina_id=excluded.cabina_id, port=excluded.port,
                           llindar_rssi=excluded.llindar_rssi""",
                        (a["id"], c["id"], a["port"], a.get("llindar_rssi", -60)))
    con.commit()
    return f"Botiga {d['id']}: {len(d['cabines'])} cabines"


def cataleg_csv(con: sqlite3.Connection, ruta: str) -> str:
    n, errors = importa_cataleg(con, Path(ruta).read_text(encoding="utf-8-sig"))
    return f"{n} variants importades" + (f"; errors: {errors[:10]}" if errors else "")


def importa_cataleg(con: sqlite3.Connection, text: str) -> tuple[int, list[str]]:
    """Importa variants del catàleg (gtin,model,color,talla,categoria,preu[,imatge_url]). Retorna (importades, errors).

    `imatge_url` (opcional, v0.5): foto de la peça; es descarrega una vegada i la serveix la plataforma."""
    from . import imatges
    n, errors, fotos = 0, [], []
    for i, f in enumerate(_llegeix_text_csv(text), start=2):
        try:
            gtin = f["gtin"].zfill(14)
            if not gtin.isdigit() or epc_mod.digit_control(gtin[:13]) != gtin[13]:
                raise ValueError(f"GTIN no vàlid {f['gtin']!r}")
            con.execute(
                """INSERT INTO catalog_sku (gtin, model, color, talla, categoria, preu_eur) VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(gtin) DO UPDATE SET model=excluded.model, color=excluded.color, talla=excluded.talla,
                   categoria=excluded.categoria, preu_eur=excluded.preu_eur""",
                (gtin, f["model"], f["color"], f["talla"], f.get("categoria") or "altres",
                 float(f["preu"].replace(",", ".")) if f.get("preu") else None))
            if (f.get("imatge_url") or "").strip():
                fotos.append((f["model"], f["color"], f["imatge_url"].strip()))
            n += 1
        except (KeyError, ValueError) as e:
            errors.append(f"Línia {i}: {e}")
    # Les variants noves hereten la fitxa d'origen d'una altra variant del mateix model.
    con.execute("""UPDATE catalog_sku SET origen_json = (
                     SELECT k2.origen_json FROM catalog_sku k2
                     WHERE k2.model = catalog_sku.model AND k2.origen_json IS NOT NULL LIMIT 1)
                   WHERE origen_json IS NULL""")
    con.commit()
    return n, errors


def etiquetes(con: sqlite3.Connection, ruta: str, botiga_id: str, url: str, sortida: str) -> str:
    """Aparella cada EPC (UHF) amb un token NFC aleatori i escriu la llista d'URL per gravar als xips.

    El token és aleatori (no es pot endevinar la fitxa d'una altra peça). Si l'EPC ja tenia
    token, es manté: així es pot tornar a executar sense invalidar etiquetes ja gravades.
    """
    files_sortida, errors = [], []
    for i, f in enumerate(_llegeix_csv(ruta), start=2):
        try:
            epc = epc_mod.normalitza(f["epc"])
            gtin = (f.get("gtin") or "").zfill(14) if f.get("gtin") else epc_mod.descodifica(f["epc"]).gtin
            if cataleg.sku(con, gtin) is None:
                raise ValueError(f"GTIN {gtin} no és al catàleg")
            existent = con.execute("SELECT nfc_token FROM etiqueta WHERE epc = ?", (epc,)).fetchone()
            token = existent["nfc_token"] if existent else secrets.token_urlsafe(9)
            con.execute("""INSERT INTO etiqueta (epc, nfc_token, gtin) VALUES (?, ?, ?)
                           ON CONFLICT(epc) DO UPDATE SET gtin=excluded.gtin""", (epc, token, gtin))
            files_sortida.append([f["epc"], gtin, f"{url.rstrip('/')}/p/{token}?b={botiga_id}"])
        except (KeyError, ValueError) as e:
            errors.append(f"Línia {i}: {e}")
    con.commit()
    with open(sortida, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["epc", "gtin", "url_nfc"])
        w.writerows(files_sortida)
    return f"{len(files_sortida)} etiquetes; URL per gravar als xips NFC a {sortida}" + (f"; errors: {errors[:10]}" if errors else "")


def sincronitza_shopify(con: sqlite3.Connection, clau: str, botiga_id: str) -> dict:
    """La integració Shopify activa de la botiga (desada des del tauler) o, si no n'hi ha,
    la configuració antiga (paràmetres shopify_* i HEBRA_SHOPIFY_TOKEN_<BOTIGA>)."""
    fila = con.execute("""SELECT id FROM integracio WHERE proveidor = 'shopify' AND actiu = 1 AND botiga_id = ?
                          ORDER BY id LIMIT 1""", (botiga_id,)).fetchone()
    if fila:
        return integracions_motor.sincronitza(con, clau, fila["id"])
    return shopify.sincronitza(con, botiga_id)


def correu_prova(cfg, a: str | None) -> int:
    """Envia un correu de prova. Retorna 0 si ha anat bé (per a configura-correu.sh)."""
    from . import correu
    if not correu.configurat(cfg):
        print("El correu no està configurat (falta HEBRA_SMTP_HOST). Executeu desplegament/configura-correu.sh.")
        return 1
    desti = a or cfg.correu_redirigeix or cfg.smtp_usuari
    try:
        enviats = correu.envia(cfg, [desti], "Correu de prova de Hebra",
                               "Si llegeixes això, la plataforma ja pot enviar informes per correu.")
    except correu.ErrorCorreu as e:
        print(e)
        return 1
    print(f"Correu de prova enviat a {', '.join(enviats)}"
          + (f" (mode de proves: tot va a {cfg.correu_redirigeix})" if cfg.correu_redirigeix else ""))
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description="Administració de Hebra")
    sub = ap.add_subparsers(dest="ordre", required=True)
    sub.add_parser("botiga").add_argument("fitxer")
    sub.add_parser("cataleg").add_argument("fitxer")
    sub.add_parser("origen").add_argument("fitxer")
    e = sub.add_parser("etiquetes")
    e.add_argument("fitxer")
    e.add_argument("--botiga", required=True)
    e.add_argument("--url", required=True, help="URL pública de la plataforma")
    e.add_argument("--sortida", default="etiquetes-nfc.csv")
    c = sub.add_parser("control")
    c.add_argument("--botiga", required=True)
    c.add_argument("--inici", required=True, help="primer dia de mesura (AAAA-MM-DD)")
    c.add_argument("--setmanes", type=int, default=6)
    sub.add_parser("processa").add_argument("--botiga", required=True)
    u = sub.add_parser("usuari", help="crea un usuari del tauler")
    u.add_argument("--correu", required=True)
    u.add_argument("--nom", required=True)
    u.add_argument("--rol", required=True, choices=auth.ROLS)
    u.add_argument("--botiga", help="obligatori per al rol botiga")
    u.add_argument("--contrasenya", help="si no s'indica, es demana (no queda a l'historial)")
    u.add_argument("--url", default=os.environ.get("HEBRA_URL_PUBLICA", ""),
                   help="adreça pública (p. ex. https://plataforma.hebraia.com) per al correu de benvinguda")
    cc = sub.add_parser("contrasenya", help="posa una contrasenya nova a un usuari que ja existeix")
    cc.add_argument("--correu", required=True)
    cp = sub.add_parser("correu", help="envia un correu de prova amb la configuració SMTP actual")
    cp.add_argument("--a", dest="a", help="destinatari (per defecte, HEBRA_CORREU_REDIRIGEIX)")
    sub.add_parser("estoc").add_argument("fitxer")
    sub.add_parser("shopify").add_argument("--botiga", required=True)
    sub.add_parser("retencio")
    sub.add_parser("copia", help="còpia de seguretat de la base de dades")
    sub.add_parser("prova-restauracio", help="simulacre: baixa la darrera còpia de fora i la restaura a part (no toca res)")
    sub.add_parser("copies", help="llista les còpies locals")
    r = sub.add_parser("restaura", help="restaura una còpia (amb el servei web aturat)")
    r.add_argument("fitxer")
    r.add_argument("--si", action="store_true", help="no demanis confirmació")
    de = sub.add_parser("demo-enllacos", help="enllaç NFC d'una peça de cada model, per gravar-lo en un adhesiu")
    de.add_argument("--botiga", default="PROVA-01")
    de.add_argument("--url", required=True, help="URL pública de la plataforma")
    dd = sub.add_parser("demo-directe", help="simula una sessió de cabina en directe (sense lector)")
    dd.add_argument("--botiga", default="PROVA-01")
    dd.add_argument("--cabina", default="1", help="número o id de la cabina")
    dd.add_argument("--model", action="append", default=[], help="codi de model, p. ex. CL-24-NAT (es pot repetir); per defecte, els dos primers")
    dd.add_argument("--minuts", type=float, default=3)
    dd.add_argument("--api", default="http://127.0.0.1:8000", help="on escolta la plataforma")
    npx = sub.add_parser("nfc-protegeix", help="associa un xip NTAG 424 DNA a una peça (peça original verificada)")
    npx.add_argument("--uid", required=True, help="UID del xip (7 bytes en hex)")
    npx.add_argument("--epc")
    npx.add_argument("--model", help="si no es dona l'EPC: la primera peça del model")
    npx.add_argument("--botiga", default="PROVA-01")
    npx.add_argument("--url", default="https://plataforma.hebraia.com")
    npr = sub.add_parser("nfc-prova", help="enllaç signat com el d'un toc real, sense xip (cada vegada un comptador nou)")
    npr.add_argument("--epc")
    npr.add_argument("--model", default="PH4012-166")
    npr.add_argument("--botiga", default="PROVA-01")
    npr.add_argument("--url", default="https://plataforma.hebraia.com")
    dp = sub.add_parser("demo-peca", help="converteix un model de prova en una peça real (mateixos enllaços NFC)")
    dp.add_argument("--model", default="CL-24-NAT", help="model de prova que es canvia")
    dp.add_argument("--nou-model", default="PH4012-166", help="codi nou del model")
    dp.add_argument("--fitxer", default=str(Path(__file__).resolve().parent.parent / "dades" / "demo-polo.json"),
                    help="dades de la peça (format de peça de hebra-origen)")
    dp.add_argument("--fet-a", help="país de confecció de l'etiqueta, codi de 2 lletres (p. ex. PE, SV, TH, MA)")
    dp.add_argument("--oblida", action="store_true",
                    help="deixa de recordar la peça: en recarregar el lot de prova tornarà a ser el model de prova")
    dp.add_argument("--foto", action="append", default=[],
                    help="foto de la peça (JPG o PNG; es pot repetir: la primera és la principal); també es poden pujar des del tauler")
    args = ap.parse_args()

    cfg = carrega()
    if args.ordre in ("copia", "copies", "restaura", "prova-restauracio"):
        sys.exit(_copies(args, cfg.ruta_bd))
    if args.ordre == "correu":
        sys.exit(correu_prova(cfg, args.a))
    con = db.connecta(cfg.ruta_bd)
    db.inicialitza(con)
    if args.ordre == "botiga":
        print(botiga(con, args.fitxer))
    elif args.ordre == "cataleg":
        print(cataleg_csv(con, args.fitxer))
    elif args.ordre == "origen":
        print(f"{cataleg.importa_origen(con, args.fitxer)} variants amb origen")
    elif args.ordre == "etiquetes":
        print(etiquetes(con, args.fitxer, args.botiga, args.url, args.sortida))
    elif args.ordre == "control":
        a = control.sorteja(args.botiga, "origen", date.fromisoformat(args.inici), args.setmanes)
        control.desa_assignacio(con, args.botiga, "origen", a)
        print(f"{len(a)} dies assignats: {sum(g == 'amb' for g in a.values())} amb origen, "
              f"{sum(g == 'sense' for g in a.values())} sense")
    elif args.ordre == "demo-enllacos":
        for e in demo_directe.enllacos(con, args.botiga, args.url):
            print(f"{e['model']} ({e['color']}, {e['talla']}): {e['url']}")
    elif args.ordre in ("nfc-protegeix", "nfc-prova"):
        base = args.url.rstrip("/")
        try:
            if args.ordre == "nfc-protegeix":
                r = autenticitat.protegeix(con, cfg.secret, args.uid, epc=args.epc, model=args.model)
                print(f"Xip {r['uid']} associat a la peça {r['epc']}.\n"
                      f"Grava'l amb NXP TagXplorer o TagWriter (SUN / SDM, PICCData xifrat i CMAC):\n"
                      f"  URL:              {base}/p/{r['token']}?b={args.botiga}&picc={'0' * 32}&cmac={'0' * 16}\n"
                      f"  Clau 1 (meta):    {r['clau_meta']}\n"
                      f"  Clau 2 (fitxer):  {r['clau_fitxer']}\n"
                      "Guarda aquestes claus només fins que el xip estigui gravat.")
            else:
                r = autenticitat.toc_simulat(con, cfg.secret, epc=args.epc, model=None if args.epc else args.model)
                print(f"Toc {r['comptador']} de la peça {r['epc']}. Obre aquest enllaç al mòbil (només val una vegada):\n"
                      f"  {base}/p/{r['token']}?b={args.botiga}&picc={r['picc']}&cmac={r['cmac']}")
        except autenticitat.ErrorXip as e:
            sys.exit(str(e))
    elif args.ordre == "demo-peca" and args.oblida:
        print("Fet: ja no es recorda." if demo_peca.oblida(con, args.nou_model) else "No es recordava cap peça amb aquest codi.")
    elif args.ordre == "demo-peca":
        try:
            r = demo_peca.canvia(con, args.model, args.nou_model,
                                 json.loads(Path(args.fitxer).read_text(encoding="utf-8")), args.fet_a,
                                 [Path(f).read_bytes() for f in args.foto])
        except demo_peca.ErrorPeca as e:
            sys.exit(str(e))
        if r.get("ja_fet"):
            print(f"{r['model']} ja hi era: ara es recorda tal com està (fotos i enllaç NFC inclosos). "
                  "Si recarregues el lot de prova, hi tornarà a ser.")
            return 0
        print(f"Fet: {args.model} ara és {r['model']} ({r['nom']}, {r['color']}), {r['variants']} talles. "
              + (f"{r['fotos']} fotos desades." if r["foto"] else "Si no en té, puja'n les fotos a «Imatges de les peces» del tauler.")
              + "\nEs recorda: si recarregues el lot de prova, el polo hi tornarà a ser amb el mateix enllaç NFC.")
    elif args.ordre == "demo-directe":
        try:
            demo_directe.executa(con, args.botiga, args.cabina, args.model, args.minuts,
                                 demo_directe.envia_http(args.api, cfg.clau_passarella))
        except demo_directe.ErrorDemo as e:
            sys.exit(str(e))
    elif args.ordre == "processa":
        n_proves = proves.processa_botiga(con, args.botiga, cfg.regla, tot=True)  # a mà: tot el període
        n_atrib = vendes.atribueix(con, args.botiga)
        n_aband = sum(alertes.detecta_abandonades(con, c["id"], tot=True) for c in con.execute(
            "SELECT id FROM cabina WHERE botiga_id = ?", (args.botiga,)).fetchall())
        print(f"{n_proves} proves, {n_atrib} vendes atribuïdes, {n_aband} peces abandonades noves")
    elif args.ordre == "usuari":
        contrasenya = args.contrasenya
        if not contrasenya:
            contrasenya = getpass.getpass("Contrasenya: ")
            if contrasenya != getpass.getpass("Repeteix-la: "):
                sys.exit("Les contrasenyes no coincideixen")
        try:
            uid = auth.crea_usuari(con, args.correu, args.nom, args.rol, contrasenya, args.botiga)
        except ValueError as e:
            sys.exit(str(e))
        print(f"Usuari {uid} creat: {args.correu} ({args.rol})")
        if args.url:
            ok = benvinguda.envia(cfg, args.nom, args.correu, args.rol, args.url.rstrip("/") + "/app/")
            print("Correu de benvinguda enviat" if ok else "No s'ha enviat el correu de benvinguda (proveu el correu amb: hebra-admin correu)")
        else:
            print("Sense correu de benvinguda: afegiu --url https://<adreça de la plataforma>")
    elif args.ordre == "contrasenya":
        nova = getpass.getpass("Contrasenya nova: ")
        if nova != getpass.getpass("Repeteix-la: "):
            sys.exit("Les contrasenyes no coincideixen")
        try:
            auth.canvia_contrasenya(con, args.correu, nova)
        except ValueError as e:
            sys.exit(str(e))
        print(f"Contrasenya canviada: {args.correu}. Les sessions obertes d'aquest usuari s'han tancat.")
    elif args.ordre == "estoc":
        n, errors = estoc.importa_csv(con, Path(args.fitxer).read_text(encoding="utf-8-sig"))
        print(f"{n} files d'estoc importades" + (f"; errors: {errors[:10]}" if errors else ""))
    elif args.ordre == "shopify":
        try:
            print(sincronitza_shopify(con, cfg.secret, args.botiga))
        except ErrorIntegracio as e:
            sys.exit(str(e))
    elif args.ordre == "retencio":
        print({**retencio.neteja(con, cfg.retencio_dies), **retencio.anonimitza_nfc(con, cfg.retencio_nfc_dies)})


def _copies(args, ruta_bd: str) -> int:
    """Ordres de còpia de seguretat. No obren la base de dades abans (la restauració la substitueix)."""
    import logging
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cc = copies.ConfigCopies()
    try:
        if args.ordre == "copia":
            e = copies.fes_copia(ruta_bd, cc)
            print(f"Còpia feta: {e['fitxer']} ({e['mida_copia'] / 1e6:.1f} MB, {e['locals']} còpies locals)")
            if e["remot"]:
                print(f"Enviada a {e['remot']}")
            elif e["error_remot"]:
                print(f"ATENCIÓ: no s'ha pogut enviar fora: {e['error_remot']}", file=sys.stderr)
                return 2
            else:
                print("ATENCIÓ: només local (HEBRA_COPIES_DESTI és buit)", file=sys.stderr)
        elif args.ordre == "prova-restauracio":
            r = copies.simulacre(ruta_bd, cc)
            print(f"Prova de restauració correcta: {r['fitxer']} ({r['origen']}), {r['taules']} taules, "
                  f"{r['files']} files (la base de dades actual en té {r['files_actuals']})")
        elif args.ordre == "copies":
            for p in copies.llista(cc.carpeta_per(ruta_bd)):
                print(f"{p}  {p.stat().st_size / 1e6:.1f} MB")
        else:
            if not args.si and input(f"Substituir {ruta_bd} per {args.fitxer}? Escriu «si»: ").strip().lower() != "si":
                print("Cancel·lat")
                return 1
            anterior = copies.restaura(args.fitxer, ruta_bd)
            print(f"Restaurada. La base de dades anterior és a {anterior}" if anterior else "Restaurada.")
    except copies.ErrorCopia as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    main()
