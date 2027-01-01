"""Paquet 1 de l'auditoria (31-12-2026): el comprador final mai veu un error tècnic i cap client veu
el nom d'un altre client."""

import importlib

from fastapi.testclient import TestClient

from hebra import auth, marques


def _app(tmp_path, monkeypatch):
    monkeypatch.setenv("HEBRA_BD", str(tmp_path / "a.db"))
    monkeypatch.setenv("HEBRA_SECRET", "secret-de-prova")
    monkeypatch.setenv("HEBRA_FRONTEND_DIST", str(tmp_path / "no-hi-es"))
    monkeypatch.setattr(auth, "ITERACIONS", 1000)
    from hebra import app as app_mod
    return importlib.reload(app_mod)


def test_enllac_nfc_inexistent_dona_pagina_amable(tmp_path, monkeypatch):
    app_mod = _app(tmp_path, monkeypatch)
    c = TestClient(app_mod.app)
    for url in ("/p/aquestnoexisteix", "/t/aquestnoexisteix"):
        r = c.get(url)
        assert r.status_code == 404
        assert r.headers["content-type"].startswith("text/html")
        assert "No trobem aquesta peça" in r.text and "detail" not in r.text
    # Un formulari caducat tampoc torna JSON.
    r = c.post("/p/aquestnoexisteix/motiu", data={"s": "x", "motiu": "talla"})
    assert r.headers["content-type"].startswith("text/html")
    # L'API continua tornant JSON.
    assert c.get("/api/v2/jo").headers["content-type"].startswith("application/json")


def test_peca_de_baixa_porta_la_marca(tmp_path, monkeypatch):
    app_mod = _app(tmp_path, monkeypatch)
    con = app_mod.con
    t = marques.nova_peca(con, "briss", "lot")
    con.execute("UPDATE marca_peca SET estat = 'baixa' WHERE token = ?", (t,))
    con.commit()
    r = TestClient(app_mod.app).get(f"/t/{t}")
    assert r.status_code == 404 and "ja no està disponible" in r.text and "Briss" in r.text


def test_cap_informe_porta_el_nom_de_mango():
    import pathlib
    assert "Pilot de Mango" not in pathlib.Path("frontend/src/lib/etiquetes.ts").read_text()
    assert "Pilot de Mango" not in pathlib.Path("hebra/analitica/informes.py").read_text()
