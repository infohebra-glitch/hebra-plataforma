"""Retenció de dades: esborra les dades crues passats N dies (HEBRA_RETENCIO_DIES, 90 per defecte).

Només s'esborren `lectura_agregada` (lectures UHF agregades) i `sensor_event`
(porta i presència). Les sessions, proves, atribucions i peces abandonades que
se n'han calculat es mantenen: el motor de proves només recalcula a partir del
primer esdeveniment que encara es conserva (vegeu hebra/proves.py).

A més (v0.11), els registres individuals de la fitxa NFC i de la pàgina de la peça deixen de ser
individuals passats HEBRA_RETENCIO_NFC_DIES (90 per defecte, el que fixi la marca al contracte):
l'identificador de la visita s'esborra i l'hora queda només com a dia. Els recomptes per peça, dia,
motiu i talla (el que fan servir els informes) es mantenen. Vegeu `anonimitza_nfc`.

L'aplicació l'executa un cop al dia (hebra/app.py).
"""

import sqlite3
from datetime import date, timedelta

from . import temps


def neteja(con: sqlite3.Connection, dies: int, avui: date | None = None) -> dict[str, int]:
    """Esborra les files de dies anteriors a avui − `dies`. Retorna quantes n'ha esborrat per taula."""
    if dies <= 0:
        return {"lectura_agregada": 0, "sensor_event": 0}
    avui = avui or date.fromisoformat(temps.ara()[:10])
    limit = (avui - timedelta(days=dies)).isoformat()
    # Comparem el dia (els 10 primers caràcters) perquè les hores poden tenir desplaçaments diferents (hivern/estiu).
    n_lectures = con.execute("DELETE FROM lectura_agregada WHERE substr(fi, 1, 10) < ?", (limit,)).rowcount
    n_sensors = con.execute("DELETE FROM sensor_event WHERE substr(ts, 1, 10) < ?", (limit,)).rowcount
    con.commit()
    return {"lectura_agregada": n_lectures, "sensor_event": n_sensors}


def anonimitza_nfc(con: sqlite3.Connection, dies: int, avui: date | None = None) -> dict[str, int]:
    """Treu tot el que fa individual un registre de la fitxa NFC més antic que avui − `dies`.

    * `esdeveniment_nfc`: l'id de la visita passa a ser un valor sense relació amb cap altre registre
      i l'hora es queda en el dia (00:00 amb el mateix desplaçament horari).
    * `peticio_talla`: l'id de la visita, igual.
    * `marca_event` (pàgina de la peça de les marques sense botiga): s'esborra l'id de la visita.
      L'`clienta_id` només existeix si la clienta ho ha acceptat i ella el pot esborrar; es manté.

    Idempotent: una fila ja anonimitzada no es torna a comptar.
    """
    buit = {"esdeveniment_nfc": 0, "peticio_talla": 0, "marca_event": 0}
    if dies <= 0:
        return buit
    avui = avui or date.fromisoformat(temps.ara()[:10])
    limit = (avui - timedelta(days=dies)).isoformat()
    n_nfc = con.execute(
        """UPDATE esdeveniment_nfc
           SET sessio_nfc = 'anonim-' || id,
               ts = substr(ts, 1, 10) || 'T00:00:00' || substr(ts, 20)
           WHERE substr(ts, 1, 10) < ? AND sessio_nfc NOT LIKE 'anonim-%'""", (limit,)).rowcount
    n_pet = con.execute(
        """UPDATE peticio_talla SET sessio_nfc = 'anonim-' || id
           WHERE substr(hora_peticio, 1, 10) < ? AND sessio_nfc NOT LIKE 'anonim-%'""", (limit,)).rowcount
    n_marca = con.execute(
        "UPDATE marca_event SET visita = NULL WHERE substr(ts, 1, 10) < ? AND visita IS NOT NULL", (limit,)).rowcount
    con.commit()
    return {"esdeveniment_nfc": n_nfc, "peticio_talla": n_pet, "marca_event": n_marca}
