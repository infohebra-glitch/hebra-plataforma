"""La fitxa canvia segons el moment de la vida de la peça (v0.11).

Botiga (`/p/{token}`): la plataforma no sap si la peça s'ha comprat (no es creua mai amb la caixa), així
que és la persona qui ho diu amb l'enllaç «Ja és teva?» (`m=casa`). Mode «casa»: primer la cura i com
combinar-la, sense botons de cabina. No es guarda res al mòbil; només es compta un esdeveniment anònim.

Marques sense botiga (`/t/{token}`): el moment surt de la data de venda que posa la marca:
  * «nova»: fins a `DIES_NOVA` dies després de la venda (benvinguda, regal, cura, primera foto);
  * «casa»: fins a `DIES_CASA` dies (àlbum, quadern, votació);
  * «record»: després (reparació, quadern, àlbum: «fa 8 mesos que és teva»).
Sense data de venda (peça a la venda o en una fira): l'ordre que ha triat la marca, sense canvis.
Només canvia l'ORDRE i la salutació: els blocs que la marca ha amagat continuen amagats.
"""

from datetime import date

DIES_NOVA = 14
DIES_CASA = 180

# Blocs de la pàgina de la peça que pugen a dalt en cada moment (la resta, en l'ordre de la marca).
PRIORITAT = {
    "nova": ["regal", "composicio", "album", "perfil"],
    "casa": ["album", "quadern", "votacio"],
    "record": ["reparacio", "quadern", "album"],
}
# Seccions de la fitxa de botiga que pugen a dalt en mode «casa».
PRIORITAT_CASA_FITXA = ["cura", "combina", "composicio", "origen", "preguntes"]

TEXTOS_FITXA = {
    "ca": {"enllac_casa": "Ja és teva? Obre la fitxa per a casa", "casa": "Ja és teva. Aquí tens com cuidar-la i amb què combinar-la.",
           "enllac_botiga": "Ets a la botiga? Torna a la fitxa de la botiga"},
    "es": {"enllac_casa": "¿Ya es tuya? Abre la ficha para casa", "casa": "Ya es tuya. Aquí tienes cómo cuidarla y con qué combinarla.",
           "enllac_botiga": "¿Estás en la tienda? Vuelve a la ficha de la tienda"},
    "fr": {"enllac_casa": "Elle est à vous ? Ouvrez la fiche pour la maison",
           "casa": "Elle est à vous. Voici comment l'entretenir et avec quoi l'associer.",
           "enllac_botiga": "Vous êtes en magasin ? Revenir à la fiche du magasin"},
    "en": {"enllac_casa": "Already yours? Open the at-home page", "casa": "It's yours now. Here's how to care for it and what to wear it with.",
           "enllac_botiga": "In the shop? Back to the in-store page"},
}

SALUTACIO = {
    "nova": {"ca": "Hola! Fa {dies} que és teva.", "es": "¡Hola! Hace {dies} que es tuya.",
             "en": "Hi! It's been yours for {dies}.", "fr": "Bonjour ! Elle est à vous depuis {dies}."},
    "casa": {"ca": "Fa {dies} que és teva.", "es": "Hace {dies} que es tuya.",
             "en": "It's been yours for {dies}.", "fr": "Elle est à vous depuis {dies}."},
    "record": {"ca": "Fa {dies} que és teva. Si cal arreglar-la, t'hi ajudem.",
               "es": "Hace {dies} que es tuya. Si hay que arreglarla, te ayudamos.",
               "en": "It's been yours for {dies}. If it needs mending, we can help.",
               "fr": "Elle est à vous depuis {dies}. Si elle a besoin d'une réparation, on vous aide."},
}
_DIES = {"ca": ("avui", "1 dia", "{n} dies", "1 mes", "{n} mesos"), "es": ("hoy", "1 día", "{n} días", "1 mes", "{n} meses"),
         "en": ("today", "1 day", "{n} days", "1 month", "{n} months"),
         "fr": ("aujourd'hui", "1 jour", "{n} jours", "1 mois", "{n} mois")}


def textos_fitxa(idioma: str) -> dict:
    return TEXTOS_FITXA.get(idioma, TEXTOS_FITXA["ca"])


def ordre_casa(seccions: list[str]) -> list[str]:
    """Seccions visibles de la fitxa de botiga reordenades per al mode «casa» (talles al final)."""
    primer = [s for s in PRIORITAT_CASA_FITXA if s in seccions]
    resta = [s for s in seccions if s not in primer and s != "talles"]
    return primer + resta + (["talles"] if "talles" in seccions else [])


def durada(dies: int, idioma: str) -> str:
    t = _DIES.get(idioma, _DIES["ca"])
    if dies <= 0:
        return t[0]
    if dies < 31:
        return t[1] if dies == 1 else t[2].replace("{n}", str(dies))
    mesos = dies // 30
    return t[3] if mesos == 1 else t[4].replace("{n}", str(mesos))


def moment_peca(venuda: str | None, avui: date) -> tuple[str | None, int | None]:
    """(moment, dies des de la venda) d'una peça de marca sense botiga; (None, None) si no consta venuda."""
    if not venuda:
        return None, None
    try:
        dies = (avui - date.fromisoformat(venuda[:10])).days
    except ValueError:
        return None, None
    dies = max(dies, 0)
    if dies <= DIES_NOVA:
        return "nova", dies
    if dies <= DIES_CASA:
        return "casa", dies
    return "record", dies


def context_marca(venuda: str | None, ordre: list[str], idioma: str, avui: date) -> dict:
    """{"moment", "salutacio", "ordre_blocs"} per a la pàgina de la peça (`peca.html`)."""
    moment, dies = moment_peca(venuda, avui)
    if moment is None:
        return {"moment": None, "salutacio": "", "ordre_blocs": list(ordre)}
    primer = [b for b in PRIORITAT[moment] if b in ordre]
    sal = SALUTACIO[moment].get(idioma, SALUTACIO[moment]["ca"]).replace("{dies}", durada(dies, idioma))
    if moment == "nova" and dies == 0:  # «Fa avui que és teva» no s'entén
        sal = {"ca": "Hola! Avui és el primer dia que és teva.", "es": "¡Hola! Hoy es el primer día que es tuya.",
               "en": "Hi! Today is its first day with you.", "fr": "Bonjour ! C'est son premier jour avec vous."
               }.get(idioma, "Hola! Avui és el primer dia que és teva.")
    return {"moment": moment, "salutacio": sal, "ordre_blocs": primer + [b for b in ordre if b not in primer]}
