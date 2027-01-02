"""Accés a la base de dades.

Fem servir sqlite3 de la llibreria estàndard i SQL escrit a mà: és el més fàcil
de llegir i revisar. Totes les consultes fan servir paràmetres (?) per evitar
injecció SQL. Per passar a PostgreSQL caldria canviar aquest mòdul (connexió i
marcador de paràmetres) i el tipus AUTOINCREMENT de schema.sql.
"""

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

ESQUEMA = Path(__file__).with_name("schema.sql")


def connecta(ruta: str) -> sqlite3.Connection:
    con = sqlite3.connect(ruta, check_same_thread=False, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    # WAL: la web pot llegir mentre el càlcul periòdic de proves escriu.
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA synchronous = NORMAL")  # segur amb WAL i força més ràpid en escriure
    return con


class ConnexioPerFil:
    """Una connexió SQLite per fil, amb la mateixa interfície que `sqlite3.Connection`.

    FastAPI executa els endpoints síncrons en un grup de fils. Una sola connexió
    compartida entre fils fa que dues peticions simultànies es trepitgin els cursors
    (respostes d'un altre usuari, 401/403/500 aleatoris). Amb WAL, cada fil té la seva.
    """

    def __init__(self, ruta: str):
        self.ruta = ruta
        self._local = threading.local()

    def connexio(self) -> sqlite3.Connection:
        con = getattr(self._local, "con", None)
        if con is None:
            con = self._local.con = connecta(self.ruta)
        return con

    def __getattr__(self, nom: str):
        return getattr(self.connexio(), nom)


def inicialitza(con: sqlite3.Connection) -> None:
    """Crea les taules si no existeixen (idempotent)."""
    con.executescript(ESQUEMA.read_text(encoding="utf-8"))
    _migra_v03_assistencia(con)
    _migra_v04(con)
    _afegeix_columna(con, "imatge_peca", "fons", "TEXT")  # v0.6: color del fons de la foto
    _afegeix_columna(con, "colleccio", "lot_prova", "INTEGER NOT NULL DEFAULT 0")  # v0.7
    # v0.8: xip NFC protegit (NTAG 424 DNA): UID, últim comptador verificat, xip simulat per a la demo.
    _afegeix_columna(con, "etiqueta", "nfc_uid", "TEXT")
    _afegeix_columna(con, "etiqueta", "nfc_ctr", "INTEGER NOT NULL DEFAULT -1")
    _afegeix_columna(con, "etiqueta", "nfc_ctr_simulat", "INTEGER NOT NULL DEFAULT -1")
    _afegeix_columna(con, "etiqueta", "nfc_simulat", "INTEGER NOT NULL DEFAULT 0")
    from . import pseudonim  # v0.11: tiquets i comandes amb HMAC i clau de la marca
    pseudonim.migra(con)
    con.commit()


def _afegeix_columna(con: sqlite3.Connection, taula: str, columna: str, definicio: str) -> None:
    if columna not in {f[1] for f in con.execute(f"PRAGMA table_info({taula})")}:
        con.execute(f"ALTER TABLE {taula} ADD COLUMN {columna} {definicio}")


def _migra_v04(con: sqlite3.Connection) -> None:
    """v0.4: referència única dels elements de la passarel·la (lots repetits no dupliquen res) i
    versió de la contrasenya a l'usuari (canviar-la tanca les sessions obertes)."""
    _afegeix_columna(con, "lectura_agregada", "ref", "TEXT")
    _afegeix_columna(con, "sensor_event", "ref", "TEXT")
    _afegeix_columna(con, "usuari", "versio_sessio", "INTEGER NOT NULL DEFAULT 0")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_lectura_ref ON lectura_agregada(ref)")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_sensor_ref ON sensor_event(ref)")


def _migra_v03_assistencia(con: sqlite3.Connection) -> None:
    """v0.3 (A.4): `peticio_talla.tipus`. SQLite no canvia el CHECK d'una taula: s'afegeix la columna si no hi és."""
    columnes = {f[1] for f in con.execute("PRAGMA table_info(peticio_talla)")}
    if "tipus" not in columnes:
        con.execute("""ALTER TABLE peticio_talla ADD COLUMN tipus TEXT NOT NULL DEFAULT 'talla'
                       CHECK (tipus IN ('talla', 'assistencia'))""")


@contextmanager
def transaccio(con: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise


def parametre(con: sqlite3.Connection, botiga_id: str | None, clau: str, defecte: str | None = None) -> str | None:
    """Valor d'un paràmetre: primer el de la botiga, després el general ('*'), i si no, `defecte`."""
    fila = con.execute(
        """SELECT valor FROM parametre WHERE clau = ? AND botiga_id IN (?, '*')
           ORDER BY botiga_id = '*' LIMIT 1""", (clau, botiga_id or "*")).fetchone()
    return fila["valor"] if fila else defecte


def desa_parametre(con: sqlite3.Connection, botiga_id: str, clau: str, valor: str) -> None:
    con.execute("""INSERT INTO parametre (botiga_id, clau, valor) VALUES (?, ?, ?)
                   ON CONFLICT(botiga_id, clau) DO UPDATE SET valor = excluded.valor""",
                (botiga_id, clau, str(valor)))
    con.commit()
