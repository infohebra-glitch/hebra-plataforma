"""Correu de benvinguda als comptes nous del tauler i de l'espai de marca, amb la informació de privacitat.

L'RGPD (art. 14) demana informar la persona quan les seves dades (nom i correu de feina) no les ha donat
ella mateixa, sinó la seva empresa. Aquest correu ho fa el mateix dia que es crea el compte: qui és
responsable (Hebra, dels comptes), què es desa, per a què, quant de temps i com exercir els drets.

No porta mai la contrasenya: es dona per un altre canal (en persona o per telèfon).
Si el correu no està configurat (SMTP), no s'envia res i qui crea el compte ho veu.
"""

import logging

from . import correu
from .config import Config

log = logging.getLogger("hebra")

CONTACTE = "clientes@hebraia.com"
POLITICA = "https://hebraia.com/privacidad/"

_ROL = {"admin": "administrador/a de Hebra", "marca": "equip de la marca", "botiga": "botiga",
        "espai": "equip de la marca"}

TEXT = """Hola{nom},

Ja tens accés a la plataforma de Hebra{on}.

  Entra a: {url}
  Usuari: {correu}
  La contrasenya te la donarem per un altre canal. Canvia-la el primer dia des de «El meu compte».

Privacitat del teu compte
-------------------------
- Responsable: Hebra (Iscle Beltran), {contacte}. Ens han donat el teu nom i el teu correu de feina
  les persones de la teva empresa que han contractat Hebra.
- Què desem: el teu nom, el teu correu, la contrasenya xifrada (no la podem llegir), el teu rol
  ({rol}) i quan entres. No fem servir galetes de publicitat ni seguiment.
- Per a què: donar-te accés, enviar-te els informes que demani la teva empresa i ajudar-te si tens
  un problema. La base és el contracte amb la teva empresa i el nostre interès legítim a fer-lo funcionar.
- Quant de temps: mentre el compte estigui actiu. Quan la teva empresa o tu ho demaneu, el donem de
  baixa i l'esborrem.
- Drets: pots demanar veure, corregir o esborrar les teves dades, o oposar-t'hi, escrivint a
  {contacte}. També pots reclamar a l'Agència Espanyola de Protecció de Dades (aepd.es).
- Més informació: {politica}

Si no esperaves aquest correu, respon-lo i ho mirem.

Hebra
"""


def text(nom: str, correu_usuari: str, rol: str, url: str, on: str = "") -> str:
    return TEXT.format(nom=f" {nom.strip()}" if (nom or "").strip() else "", correu=correu_usuari, url=url,
                       on=f" ({on})" if on else "", rol=_ROL.get(rol, rol), contacte=CONTACTE, politica=POLITICA)


def envia(cfg: Config, nom: str, correu_usuari: str, rol: str, url: str, on: str = "") -> bool:
    """Envia la benvinguda. Torna True si s'ha enviat; False si el correu no està configurat o ha fallat."""
    if not correu.configurat(cfg):
        log.warning("Compte nou %s sense correu de benvinguda: el correu (SMTP) no està configurat", correu_usuari)
        return False
    try:
        correu.envia(cfg, [correu_usuari], "Benvinguda a Hebra: el teu accés i la teva privacitat",
                     text(nom, correu_usuari, rol, url, on))
        return True
    except correu.ErrorCorreu as e:
        log.warning("No s'ha pogut enviar la benvinguda a %s: %s", correu_usuari, e)
        return False
