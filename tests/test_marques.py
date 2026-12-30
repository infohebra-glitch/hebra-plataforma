"""Marques sense botiga (v0.9): espais de Briss i Nòmada, pàgina de la peça i cervell."""

import importlib
import re

import pytest
from fastapi.testclient import TestClient

CONTRA = "contrasenya-llarga"


@pytest.fixture
def entorn(tmp_path, monkeypatch):
    monkeypatch.setenv("HEBRA_BD", str(tmp_path / "app.db"))
    from hebra import app as app_mod
    app_mod = importlib.reload(app_mod)
    from hebra import auth, marques
    con = app_mod.con
    auth.crea_usuari(con, "admin@x.com", "Iscle", "admin", CONTRA)
    marques.crea_usuari(con, "briss", "ada@x.com", "Ada", CONTRA)
    marques.crea_usuari(con, "nomada", "pere@x.com", "Pere", CONTRA)
    return app_mod, con, marques


def _entra_marca(app_mod, correu):
    c = TestClient(app_mod.app)
    r = c.post("/m/entra", data={"correu": correu, "contrasenya": CONTRA}, follow_redirects=False)
    assert r.status_code == 303
    return c


def _entra_admin(app_mod):
    c = TestClient(app_mod.app)
    r = c.post("/cervell/entra", data={"correu": "admin@x.com", "contrasenya": CONTRA}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/cervell/"
    return c


def _peca_activa(c, con, marca="briss"):
    c.post(f"/m/{marca}/models", data={"nom": "Necky rosa", "colleccio": "Drop 04", "unitats": "40"})
    mid = con.execute("SELECT id FROM marca_model WHERE marca_id=?", (marca,)).fetchone()[0]
    r = c.post(f"/m/{marca}/activar", data={"model_id": str(mid), "numero": "1", "canal": "instagram"},
               follow_redirects=False)
    return r.headers["location"].split("fet=")[1]


def test_espais_inicials(entorn):
    _, con, marques = entorn
    ids = {r[0] for r in con.execute("SELECT id FROM marca")}
    assert {"briss", "nomada"} <= ids
    marques.crea_espais_inicials(con)  # idempotent
    assert con.execute("SELECT COUNT(*) FROM marca WHERE id IN ('briss','nomada')").fetchone()[0] == 2
    assert marques.config(con, "briss")["colors"]["principal"].upper() == "#C2185B"


def test_pantalles_de_la_marca_i_aillament(entorn):
    app_mod, con, _ = entorn
    c = _entra_marca(app_mod, "ada@x.com")
    for u in ["", "peces", "activar", "activar?mode=gravades", "comunitat", "clientes", "historic", "espai"]:
        assert c.get(f"/m/briss/{u}").status_code == 200, u
    assert c.get("/m/nomada/", follow_redirects=False).status_code == 303
    assert c.get("/cervell/", follow_redirects=False).headers["location"] == "/cervell/entra"
    assert TestClient(app_mod.app).get("/m/briss/", follow_redirects=False).status_code == 303


def test_etiqueta_buida_i_lot_gravat(entorn):
    app_mod, con, _ = entorn
    c = _entra_marca(app_mod, "ada@x.com")
    tok = _peca_activa(c, con)
    assert con.execute("SELECT estat, origen FROM marca_peca WHERE token=?", (tok,)).fetchone()[:] == ("activa", "demanda")
    r = c.get(f"/m/briss/activar?fet={tok}")
    assert f"/t/{tok}" in r.text and 'id="grava"' in r.text
    r = c.post("/m/briss/lot", data={"n": "5"})
    assert r.status_code == 200 and r.text.count("/t/") == 5
    lliure = con.execute("SELECT token FROM marca_peca WHERE marca_id='briss' AND estat='lliure'").fetchone()[0]
    # La marca toca l'etiqueta gravada: li surt el formulari d'activació.
    assert "activa" in c.get(f"/t/{lliure}").text.lower()
    mid = con.execute("SELECT id FROM marca_model WHERE marca_id='briss'").fetchone()[0]
    c.post(f"/t/{lliure}/activa", data={"model_id": str(mid), "numero": "2", "canal": "fira"})
    assert con.execute("SELECT estat FROM marca_peca WHERE token=?", (lliure,)).fetchone()[0] == "activa"


def test_clienta_sense_galeta_fins_que_vol(entorn):
    app_mod, con, _ = entorn
    tok = _peca_activa(_entra_marca(app_mod, "ada@x.com"), con)
    cl = TestClient(app_mod.app)
    r = cl.get(f"/t/{tok}")
    assert r.status_code == 200 and not any(k.startswith("hebra_c_") for k in cl.cookies.keys())
    assert "<script>" not in r.text
    v = re.search(r'data-v="([^"]+)"', r.text).group(1)
    tocs = con.execute("SELECT COUNT(*) FROM marca_event WHERE tipus='toc' AND token=?", (tok,)).fetchone()[0]
    assert tocs == 1
    cl.post(f"/t/{tok}/perfil", data={"v": v, "franja": "25-34", "genere": "dona", "zona": "Baqueira"})
    assert "hebra_c_briss" in cl.cookies.keys()
    fila = con.execute("SELECT franja_edat, zona FROM marca_clienta WHERE marca_id='briss'").fetchone()
    assert fila[:] == ("25-34", "Baqueira")
    cl.post(f"/t/{tok}/oblida", data={"v": v})
    assert con.execute("SELECT COUNT(*) FROM marca_clienta WHERE marca_id='briss'").fetchone()[0] == 0


def test_menors_de_14_no_es_guarda(entorn):
    app_mod, con, _ = entorn
    tok = _peca_activa(_entra_marca(app_mod, "ada@x.com"), con)
    cl = TestClient(app_mod.app)
    v = re.search(r'data-v="([^"]+)"', cl.get(f"/t/{tok}").text).group(1)
    cl.post(f"/t/{tok}/perfil", data={"v": v, "franja": "<14", "genere": "noia", "zona": "Sort"})
    fila = con.execute("SELECT franja_edat, genere, zona FROM marca_clienta").fetchone()
    assert fila is None or (fila[1] is None and fila[2] is None)


def test_tocs_de_la_marca_no_compten(entorn):
    app_mod, con, _ = entorn
    c = _entra_marca(app_mod, "ada@x.com")
    tok = _peca_activa(c, con)
    c.get(f"/t/{tok}")
    c.get(f"/t/{tok}")
    assert con.execute("SELECT COUNT(*) FROM marca_event WHERE tipus='toc'").fetchone()[0] == 0


def test_foto_nomes_publica_si_aprovada(entorn):
    app_mod, con, marques = entorn
    c = _entra_marca(app_mod, "ada@x.com")
    tok = _peca_activa(c, con)
    cl = TestClient(app_mod.app)
    v = re.search(r'data-v="([^"]+)"', cl.get(f"/t/{tok}").text).group(1)
    r = cl.post(f"/t/{tok}/foto", data={"v": v, "text": "a Baqueira"},
                files={"fitxer": ("f.png", marques._png_prova(__import__("random").Random(1)), "image/png")})
    assert r.status_code in (200, 303)
    iid = con.execute("SELECT id FROM marca_imatge WHERE tipus='clienta'").fetchone()[0]
    assert TestClient(app_mod.app).get(f"/m/img/{iid}").status_code == 404
    assert c.get(f"/m/img/{iid}").status_code == 200
    c.post(f"/m/briss/fotos/{iid}", data={"estat": "aprovada"})
    assert TestClient(app_mod.app).get(f"/m/img/{iid}").status_code == 200


def test_cervell_i_dades_de_prova(entorn):
    app_mod, con, marques = entorn
    marques.omple_prova(con)
    a = _entra_admin(app_mod)
    for u in ["/cervell/", "/cervell/?prova=1", "/m/prova-hebra/", "/m/prova-hebra/historic?mesos=12",
              "/m/prova-hebra/clientes", "/m/briss/"]:
        assert a.get(u).status_code == 200, u
    cid = con.execute("SELECT id FROM marca_clienta WHERE marca_id='prova-hebra' LIMIT 1").fetchone()[0]
    assert a.get(f"/m/prova-hebra/clientes/{cid}").status_code == 200
    r = a.get("/cervell/exporta.csv?prova=1")
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
    assert cid not in r.text  # pseudonimitzat
    res = marques.resum(con, "prova-hebra")
    assert len(res["historic"]) == 6
    assert marques.recomanacions(con, "prova-hebra")
    assert marques.fidels_per_mes(con, "prova-hebra", marques.mesos(__import__("datetime").date.today()))
    # Sense ?prova=1 el cervell no compta la marca de prova.
    assert all(f["id"] != "prova-hebra" for f in marques.cervell(con)["marques"])


def test_personalitzar_espai(entorn):
    app_mod, con, marques = entorn
    c = _entra_marca(app_mod, "pere@x.com")
    r = c.post("/m/nomada/espai", data={"color_principal": "#123456", "color_fons": "#FFFFFF",
                                        "color_text": "#111111", "historia": "Una història per cim",
                                        "idiomes": ["ca", "fr"], "bloc_historia": "1", "bloc_quadern": "1"},
               follow_redirects=False)
    assert r.status_code == 303 and "ok=" in r.headers["location"]
    cfg = marques.config(con, "nomada")
    assert cfg["colors"]["principal"] == "#123456" and cfg["idiomes"] == ["ca", "fr"]
    assert cfg["blocs"]["quadern"] and not cfg["blocs"]["album"]
    r = c.post("/m/nomada/espai", data={"color_principal": "vermell"}, follow_redirects=False)
    assert "error=" in r.headers["location"]
    assert marques.config(con, "nomada")["colors"]["principal"] == "#123456"


def test_dades_de_prova_mai_a_marques_reals(entorn):
    _, con, marques = entorn
    with pytest.raises(ValueError):
        marques.omple_prova(con, "briss")
    assert con.execute("SELECT COUNT(*) FROM marca_peca WHERE marca_id='briss'").fetchone()[0] == 0
    marques.omple_prova(con)
    assert con.execute("SELECT prova FROM marca WHERE id='prova-hebra'").fetchone()[0] == 1
    assert con.execute("SELECT COUNT(*) FROM marca_peca WHERE marca_id IN ('briss','nomada')").fetchone()[0] == 0
