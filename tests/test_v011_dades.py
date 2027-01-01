"""v0.11: índex d'ajust de talla, euros perduts per falta de talla i fitxa segons el moment de la peça."""

import importlib
import re
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from hebra import analitica as A, db, moments, simulador, temps
from hebra.analitica import ajust_talla as _  # noqa: F401  (el submòdul queda a sys.modules)
from hebra.analitica.ajust_talla import ajust_fitxa, veredicte

CONTRA = "contrasenya-llarga-1"


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    c = db.connecta(str(tmp_path_factory.mktemp("v011") / "sim.db"))
    db.inicialitza(c)
    simulador.simula(c, date(2026, 11, 16), setmanes=4)
    yield c
    c.close()


F = A.Filtre(None, date(2026, 11, 16), date(2026, 12, 13))


# ---------------------------------------------------------------- Ajust de talla


def test_veredicte_regles():
    assert veredicte(7, 7, 0) is None                    # mostra massa petita
    assert veredicte(10, 7, 2) == "petit"                # 70 % es queda la més gran
    assert veredicte(10, 2, 7) == "gran"
    assert veredicte(10, 5, 5) == "com_sempre"
    assert veredicte(10, 6, 3) == "com_sempre"           # 60 % no arriba al llindar


def test_ajust_talla_forma_i_coherencia(sim):
    r = A.ajust_talla(sim, F)
    assert set(r) >= {"periode", "resum", "models", "text", "minim_decisives", "llindar"}
    assert r["models"], "el simulador té sessions amb dues talles del mateix model"
    for m in r["models"]:
        assert m["una_mes"] + m["una_menys"] <= m["decisives"] <= m["sessions_dubte"] <= m["sessions_model"]
        assert m["veredicte"] == veredicte(m["decisives"], m["una_mes"], m["una_menys"])
        assert m["mostra_petita"] == (m["veredicte"] is None)
    assert sum(r["resum"].values()) == len(r["models"])
    # Els models que no tallen com sempre van primer.
    ordre = [m["veredicte"] for m in r["models"]]
    assert ordre == sorted(ordre, key=lambda v: {"petit": 0, "gran": 0, "com_sempre": 1, None: 2}[v])


def test_ajust_fitxa_igual_que_el_tauler(sim):
    """La fitxa NFC (consulta només del model) diu el mateix que la pantalla de Talles."""
    avui = date(2026, 12, 13)
    tauler = {m["model"]: m for m in A.ajust_talla(sim, A.Filtre(None, avui - timedelta(days=120), avui))["models"]}
    for model, m in tauler.items():
        a = ajust_fitxa(sim, model, "es", avui)
        if m["veredicte"] is None:
            assert a is None
        else:
            assert a["veredicte"] == m["veredicte"] and str(m["decisives"]) in a["nota"]
            assert a["text"].startswith("Talla")


# ---------------------------------------------------------------- Euros perduts


def test_vendes_perdudes(sim):
    v = A.vendes_perdudes(sim, F)
    d = A.demanda_perduda(sim, F)
    assert v["peticions"] == d["total"] > 0
    assert v["total_eur"] == pytest.approx(sum(x["eur"] for x in v["per_variant"]), abs=0.05)
    assert v["total_eur"] == pytest.approx(d["total_eur"], abs=0.05)
    assert v["total_eur"] == pytest.approx(sum(s["eur"] for s in v["setmanes"]), abs=0.05)
    assert [s["setmana"] for s in v["setmanes"]] == ["2026-11-16", "2026-11-23", "2026-11-30", "2026-12-07"]
    for x in v["per_variant"]:
        assert x["eur"] == pytest.approx(x["peticions"] * x["preu"] * x["conversio"], rel=0.01)  # conversió arrodonida
        assert x["font"] in ("model", "categoria", "botiga")
    assert [x["eur"] for x in v["per_variant"]] == sorted((x["eur"] for x in v["per_variant"]), reverse=True)
    assert "Has perdut uns" in v["text"] and "€" in v["text"]
    # Cada variant de la demanda perduda porta els seus euros.
    assert all("eur" in x for x in d["per_variant"])


def test_vendes_perdudes_sense_peticions(sim):
    buit = A.Filtre(None, date(2020, 1, 6), date(2020, 1, 12))
    v = A.vendes_perdudes(sim, buit)
    assert v["peticions"] == 0 and v["total_eur"] is None and len(v["setmanes"]) == 1


# ---------------------------------------------------------------- Moments


def test_moment_peca_marca():
    avui = date(2027, 3, 1)
    assert moments.moment_peca(None, avui) == (None, None)
    assert moments.moment_peca("2027-02-25T10:00:00+01:00", avui) == ("nova", 4)
    assert moments.moment_peca("2026-12-01", avui)[0] == "casa"
    assert moments.moment_peca("2026-06-01", avui)[0] == "record"
    ordre = ["historia", "numero", "regal", "album", "votacio", "quadern", "reparacio", "composicio", "perfil"]
    c = moments.context_marca("2026-06-01", ordre, "ca", avui)
    assert c["ordre_blocs"][0] == "reparacio" and sorted(c["ordre_blocs"]) == sorted(ordre)
    assert "mesos" in c["salutacio"]
    assert moments.context_marca(None, ordre, "ca", avui)["ordre_blocs"] == ordre
    assert moments.ordre_casa(["talles", "composicio", "origen", "cura", "combina"]) == [
        "cura", "combina", "composicio", "origen", "talles"]


@pytest.fixture
def app_botiga(tmp_path, monkeypatch):
    monkeypatch.setenv("HEBRA_BD", str(tmp_path / "app.db"))
    monkeypatch.setenv("HEBRA_FRONTEND_DIST", str(tmp_path / "no-hi-es"))
    from hebra import app as app_mod
    app_mod = importlib.reload(app_mod)
    con = app_mod.con
    simulador.prepara_botiga(con)
    simulador._peces_fisiques(con, per_sku=1)
    return app_mod, con


def test_fitxa_per_a_casa(app_botiga):
    app_mod, con = app_botiga
    tok = con.execute("""SELECT e.nfc_token FROM etiqueta e JOIN catalog_sku k ON k.gtin = e.gtin
                         WHERE k.model = 'CL-24-NAT' LIMIT 1""").fetchone()[0]
    cl = TestClient(app_mod.app)
    r = cl.get(f"/p/{tok}?b=BCN-01")
    assert r.status_code == 200 and "m=casa" in r.text          # fora del provador: enllaç «Ja és teva?»
    s = re.search(r'name="s" value="([^"]+)"', r.text).group(1)
    r = cl.get(f"/p/{tok}?b=BCN-01&s={s}&m=casa&lang=ca")
    assert "Ja és teva. Aquí tens com cuidar-la" in r.text
    assert 'action="/p/' + tok + '/talla"' not in r.text          # sense botons de cabina
    assert "Torna a la fitxa de la botiga" in r.text
    cl.get(f"/p/{tok}?b=BCN-01&s={s}&m=casa&lang=es")             # canviar d'idioma no compta dues vegades
    n = con.execute("SELECT COUNT(*) FROM esdeveniment_nfc WHERE tipus='moment' AND valor='casa'").fetchone()[0]
    assert n == 1


@pytest.fixture
def app_marca(tmp_path, monkeypatch):
    monkeypatch.setenv("HEBRA_BD", str(tmp_path / "app.db"))
    from hebra import app as app_mod
    app_mod = importlib.reload(app_mod)
    from hebra import marques
    marques.crea_usuari(app_mod.con, "briss", "ada@x.com", "Ada", CONTRA)
    return app_mod, app_mod.con


def test_pagina_peca_segons_moment(app_marca):
    app_mod, con = app_marca
    c = TestClient(app_mod.app)
    c.post("/m/entra", data={"correu": "ada@x.com", "contrasenya": CONTRA}, follow_redirects=False)
    c.post("/m/briss/models", data={"nom": "Necky rosa", "colleccio": "Drop 04", "unitats": "40"})
    mid = con.execute("SELECT id FROM marca_model WHERE marca_id='briss'").fetchone()[0]
    r = c.post("/m/briss/activar", data={"model_id": str(mid), "numero": "1", "canal": "instagram"},
               follow_redirects=False)
    tok = r.headers["location"].split("fet=")[1]
    cl = TestClient(app_mod.app)
    assert "pc-moment" not in cl.get(f"/t/{tok}").text           # encara no consta venuda
    fa = (date.fromisoformat(temps.ara()[:10]) - timedelta(days=240)).isoformat()
    con.execute("UPDATE marca_peca SET estat='venuda', venuda=? WHERE token=?", (fa, tok))
    con.commit()
    r = cl.get(f"/t/{tok}?lang=ca")
    assert "pc-moment-record" in r.text and "mesos que és teva" in r.text
