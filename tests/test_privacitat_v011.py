"""v0.11 (02-01-2027): accions tècniques de privacitat pendents abans del primer pilot (doc 35, C.3 #13, #14,
#16 i #17): tiquets amb HMAC i clau de la marca, fitxa NFC sense registres individuals passats 90 dies,
correu de benvinguda dels comptes i privacitat de la fitxa amb el nom de cada marca."""

import hashlib
import importlib
from datetime import date

from fastapi.testclient import TestClient

from hebra import auth, benvinguda, correu, db, devolucions, fitxa_config, marques, pseudonim, retencio, vendes


def _app(tmp_path, monkeypatch):
    monkeypatch.setenv("HEBRA_BD", str(tmp_path / "a.db"))
    monkeypatch.setenv("HEBRA_SECRET", "secret-de-prova")
    monkeypatch.setenv("HEBRA_FRONTEND_DIST", str(tmp_path / "no-hi-es"))
    monkeypatch.setattr(auth, "ITERACIONS", 1000)
    from hebra import app as app_mod
    return importlib.reload(app_mod)


# ---------------------------------------------------------------- #13 tiquets amb HMAC

def test_tiquet_es_hmac_amb_la_clau_de_la_marca(con, monkeypatch):
    con.execute("INSERT INTO botiga (id, nom) VALUES ('B', 'B')")
    vendes.importa_csv(con, "data_hora,botiga,gtin,quantitat,tiquet\n2026-11-16,B,111,1,T-000123\n")
    desat = con.execute("SELECT tiquet_hash FROM venda_linia").fetchone()[0]
    sense_clau = hashlib.sha256(f"{vendes.SAL_TIQUET}:T-000123".encode()).hexdigest()
    assert desat != sense_clau and "T-000123" not in desat and len(desat) == 64
    # Una altra marca (una altra clau) dona una empremta diferent per al mateix tiquet.
    monkeypatch.setenv("HEBRA_SAL_TIQUET", "una-altra-marca-amb-una-altra-clau")
    assert vendes._hash_tiquet("T-000123") != desat


def test_migracio_de_les_empremtes_antigues_dona_el_mateix_que_importar_avui(tmp_path):
    ruta = str(tmp_path / "antiga.db")
    c = db.connecta(ruta)
    db.inicialitza(c)
    # Simulem una base de dades d'abans: empremta SHA-256 sense clau i migració no feta.
    c.execute("DELETE FROM parametre WHERE clau = ?", (pseudonim.PARAMETRE_MIGRAT,))
    c.execute("INSERT INTO botiga (id, nom) VALUES ('B', 'B')")
    antiga = hashlib.sha256(f"{vendes.SAL_TIQUET}:T-9".encode()).hexdigest()
    c.execute("INSERT INTO venda_linia (botiga_id, data, gtin, quantitat, tiquet_hash) VALUES ('B', '2026-11-16', '1', 1, ?)", (antiga,))
    ref_antiga = hashlib.sha256(("devolucio:" + devolucions.SAL + ":PED-1|1|1").encode()).hexdigest()
    c.execute("INSERT INTO devolucio_online (ref, data, gtin) VALUES (?, '2026-11-20', '1')", (ref_antiga,))
    c.commit()
    db.inicialitza(c)
    assert c.execute("SELECT tiquet_hash FROM venda_linia").fetchone()[0] == vendes._hash_tiquet("T-9")
    assert c.execute("SELECT ref FROM devolucio_online").fetchone()[0] == devolucions._ref("PED-1", "1", "1")
    # Només una vegada.
    db.inicialitza(c)
    assert c.execute("SELECT tiquet_hash FROM venda_linia").fetchone()[0] == vendes._hash_tiquet("T-9")
    c.close()


# ---------------------------------------------------------------- #14 fitxa NFC als 90 dies

def test_fitxa_nfc_deixa_de_ser_individual_passats_90_dies(con):
    con.execute("INSERT INTO botiga (id, nom) VALUES ('B', 'B')")
    for ts, s in [("2026-09-01T18:42:10+02:00", "vella"), ("2026-12-20T11:05:00+01:00", "nova")]:
        con.execute("""INSERT INTO esdeveniment_nfc (sessio_nfc, ts, botiga_id, gtin, tipus, valor, idioma)
                       VALUES (?, ?, 'B', '111', 'motiu_no_compra', 'preu', 'ca')""", (s, ts))
        con.execute("""INSERT INTO peticio_talla (sessio_nfc, botiga_id, gtin_origen, gtin_demanat, talla_demanada, hora_peticio)
                       VALUES (?, 'B', '111', '112', 'M', ?)""", (s, ts))
    marques.crea_marca(con, "lli", "Lli")
    con.execute("INSERT INTO marca_event (marca_id, token, visita, tipus, ts) VALUES ('lli', 't', 'v1', 'toc', '2026-09-01T10:00:00+02:00')")
    con.execute("INSERT INTO marca_event (marca_id, token, visita, tipus, ts) VALUES ('lli', 't', 'v2', 'toc', '2026-12-20T10:00:00+01:00')")
    con.commit()

    n = retencio.anonimitza_nfc(con, 90, avui=date(2027, 1, 2))
    assert n == {"esdeveniment_nfc": 1, "peticio_talla": 1, "marca_event": 1}
    vella, nova = con.execute("SELECT sessio_nfc, ts FROM esdeveniment_nfc ORDER BY id").fetchall()
    assert vella["sessio_nfc"].startswith("anonim-") and vella["ts"] == "2026-09-01T00:00:00+02:00"
    assert tuple(nova) == ("nova", "2026-12-20T11:05:00+01:00")
    # Els recomptes per peça, dia i motiu es mantenen.
    assert con.execute("SELECT COUNT(*) FROM esdeveniment_nfc WHERE valor = 'preu'").fetchone()[0] == 2
    assert [r[0] for r in con.execute("SELECT visita FROM marca_event ORDER BY id")] == [None, "v2"]
    assert retencio.anonimitza_nfc(con, 90, avui=date(2027, 1, 2)) == {"esdeveniment_nfc": 0, "peticio_talla": 0, "marca_event": 0}
    assert retencio.anonimitza_nfc(con, 0)["esdeveniment_nfc"] == 0


# ---------------------------------------------------------------- #16 correu de benvinguda

def test_benvinguda_informa_i_no_porta_la_contrasenya():
    t = benvinguda.text("Anna", "anna@marca.cat", "marca", "https://plataforma.hebraia.com/app/")
    assert "Hola Anna" in t and "anna@marca.cat" in t and "https://plataforma.hebraia.com/app/" in t
    for x in ("Responsable", "Drets", "aepd.es", "clientes@hebraia.com", "Quant de temps"):
        assert x in t


def test_crear_usuari_envia_benvinguda(tmp_path, monkeypatch):
    app_mod = _app(tmp_path, monkeypatch)
    enviats = []
    monkeypatch.setattr(correu, "configurat", lambda cfg: True)
    monkeypatch.setattr(correu, "envia", lambda cfg, dest, assumpte, text, adjunts=(): enviats.append((dest, assumpte, text)) or dest)
    auth.crea_usuari(app_mod.con, "admin@hebra.cat", "Admin", "admin", "contrasenya-admin")
    c = TestClient(app_mod.app)
    assert c.post("/api/v2/sessio", json={"correu": "admin@hebra.cat", "contrasenya": "contrasenya-admin"}).status_code == 200
    r = c.post("/api/v2/usuaris", json={"correu": "anna@marca.cat", "nom": "Anna", "rol": "marca", "contrasenya": "una-contrasenya-llarga"})
    assert r.status_code == 200 and r.json()["benvinguda_enviada"] is True
    dest, assumpte, text = enviats[-1]
    assert dest == ["anna@marca.cat"] and "privacitat" in assumpte and "una-contrasenya-llarga" not in text


def test_sense_correu_configurat_no_falla(tmp_path, monkeypatch):
    app_mod = _app(tmp_path, monkeypatch)
    assert benvinguda.envia(app_mod.cfg, "Anna", "anna@marca.cat", "marca", "https://x/app/") is False


# ---------------------------------------------------------------- #17 privacitat amb el nom de la marca

def test_privacitat_de_la_fitxa_diu_la_marca_i_el_contacte(tmp_path, monkeypatch):
    app_mod = _app(tmp_path, monkeypatch)
    con = app_mod.con
    fitxa_config.desa(con, None, {"aparença": {"nom_marca": "Lli", "correu_privacitat": "dades@lli.cat"}})
    c = TestClient(app_mod.app)
    r = c.get("/privacitat?lang=es&torna=/p/abc?b=B")
    assert r.status_code == 200 and "Lli" in r.text and "dades@lli.cat" in r.text and "90 días" in r.text
    assert 'href="/p/abc?b=B"' in r.text
    # Cap enllaç de tornada cap a fora.
    assert "evil" not in c.get("/privacitat?torna=https://evil.example").text
    # Marca sense botiga: el seu nom; sense correu propi, el contacte de Hebra.
    r = c.get("/privacitat/m/briss?lang=ca")
    assert r.status_code == 200 and "Briss" in r.text and "clientes@hebraia.com" in r.text and "Oblida" in r.text
    assert c.get("/privacitat/m/no-existeix").status_code == 404


def test_correu_de_privacitat_es_valida(con):
    import pytest
    with pytest.raises(fitxa_config.ErrorConfig):
        fitxa_config.desa(con, None, {"aparença": {"correu_privacitat": "no és un correu"}})
