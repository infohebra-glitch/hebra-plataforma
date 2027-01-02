"""Pseudonimització dels números de tiquet i de comanda amb una clau secreta per marca (HMAC-SHA256).

Abans es desava `SHA-256(sal:tiquet)`. Un número de tiquet és curt i previsible: qui tingués la base de
dades i la sal podia provar tots els números fins a trobar-lo. Ara el valor desat és

    HMAC-SHA256(clau, SHA-256(sal:tiquet))

amb `clau = HEBRA_SAL_TIQUET`, una clau aleatòria que només és a la configuració del servidor
(/etc/hebra/plataforma.env), mai a la base de dades ni a les còpies. Com que hi ha una instal·lació per
marca, la clau és de cada marca: les empremtes d'una marca no es poden creuar amb les d'una altra.

Fer l'HMAC sobre l'empremta antiga permet convertir les files que ja hi havia sense conèixer els tiquets
(`migra`): el resultat és exactament el mateix que si s'haguessin importat avui.
"""

import hashlib
import hmac
import os
import sqlite3

CLAU_DEV = "hebra-mvp"
PARAMETRE_MIGRAT = "pseudonim_hmac_v1"


def clau() -> str:
    return os.environ.get("HEBRA_SAL_TIQUET", CLAU_DEV)


def _hmac(empremta: str) -> str:
    return hmac.new(clau().encode(), empremta.encode(), hashlib.sha256).hexdigest()


def pseudonim(text: str) -> str:
    """Empremta amb clau d'un text (tiquet, comanda...). Sempre la mateixa per al mateix text i la mateixa clau."""
    return _hmac(hashlib.sha256(text.encode()).hexdigest())


def migra(con: sqlite3.Connection) -> int:
    """Converteix una sola vegada les empremtes SHA-256 antigues a HMAC. Torna quantes files ha canviat."""
    if con.execute("SELECT 1 FROM parametre WHERE botiga_id = '*' AND clau = ?", (PARAMETRE_MIGRAT,)).fetchone():
        return 0
    con.create_function("hebra_hmac", 1, lambda v: None if v is None else _hmac(v), deterministic=True)
    n = con.execute("UPDATE venda_linia SET tiquet_hash = hebra_hmac(tiquet_hash) WHERE tiquet_hash IS NOT NULL").rowcount
    n += con.execute("UPDATE devolucio_online SET ref = hebra_hmac(ref)").rowcount
    con.execute("INSERT INTO parametre (botiga_id, clau, valor) VALUES ('*', ?, '1')", (PARAMETRE_MIGRAT,))
    return n
