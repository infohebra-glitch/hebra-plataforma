"""Informació de privacitat de la fitxa NFC i de la pàgina de la peça, amb el nom de cada marca.

La marca és la responsable de les dades de la fitxa i Hebra n'és l'encarregada (doc 35, A2). La fitxa
enllaça aquí amb el nom i el contacte de la marca que la serveix, en l'idioma de la clienta:

  * /privacitat?lang=ca                 fitxa NFC de la botiga (marca de la instal·lació)
  * /privacitat/m/{marca_id}?lang=ca    pàgina de la peça d'una marca sense botiga

El text és un resum del document complet (hebraia.com/privacitat) i diu el termini real que aplica la
plataforma (HEBRA_RETENCIO_NFC_DIES).
"""

CONTACTE_HEBRA = "clientes@hebraia.com"
IDIOMES = ("ca", "es", "en", "fr")
# La política completa de la fitxa a la web (hebraia.com no té francès: l'anglès).
POLITICA = {"ca": "https://hebraia.com/ca/privacidad-ficha/", "es": "https://hebraia.com/privacidad-ficha/",
            "en": "https://hebraia.com/en/privacidad-ficha/", "fr": "https://hebraia.com/en/privacidad-ficha/"}

# Cada secció: (títol, [paràgrafs]). Variables: {marca}, {correu}, {dies}.
_COMU = {
    "ca": {
        "titol": "Privacitat d'aquesta pàgina",
        "frase": "Pots consultar la peça sense donar cap dada: comptem quantes vegades es consulta la peça, no qui la consulta.",
        "no_titol": "Què no registrem",
        "no": ["Ni el teu nom, ni el teu telèfon, ni el teu correu (tret que tu ens els escriguis).",
               "Ni la teva ubicació, ni cap galeta, ni cap identificador del teu mòbil.",
               "L'adreça IP només es fa servir un instant per evitar abusos i no es desa."],
        "temps_titol": "Quant de temps",
        "temps": "Passats {dies} dies, els registres deixen de ser individuals: se n'esborra el codi de visita i només en queden recomptes per peça i dia.",
        "resp_titol": "Qui n'és responsable",
        "resp": "Les dades d'aquesta pàgina són de {marca}, que n'és la responsable. Hebra serveix la pàgina per encàrrec de {marca}, amb un contracte que li prohibeix fer-les servir per a res més.",
        "drets": "Per exercir els teus drets (accés, supressió, oposició...) o per a qualsevol dubte, escriu a {correu}. També pots reclamar a l'Agència Espanyola de Protecció de Dades (aepd.es).",
        "mes": "Política de privacitat completa",
        "torna": "Torna a la peça",
    },
    "es": {
        "titol": "Privacidad de esta página",
        "frase": "Puedes consultar la prenda sin dar ningún dato: contamos cuántas veces se consulta la prenda, no quién la consulta.",
        "no_titol": "Qué no registramos",
        "no": ["Ni tu nombre, ni tu teléfono, ni tu correo (salvo que tú nos los escribas).",
               "Ni tu ubicación, ni ninguna cookie, ni ningún identificador de tu móvil.",
               "La dirección IP solo se usa un instante para evitar abusos y no se guarda."],
        "temps_titol": "Durante cuánto tiempo",
        "temps": "Pasados {dies} días, los registros dejan de ser individuales: se borra el código de visita y solo quedan recuentos por prenda y día.",
        "resp_titol": "Quién es responsable",
        "resp": "Los datos de esta página son de {marca}, que es su responsable. Hebra sirve la página por encargo de {marca}, con un contrato que le prohíbe usarlos para nada más.",
        "drets": "Para ejercer tus derechos (acceso, supresión, oposición...) o para cualquier duda, escribe a {correu}. También puedes reclamar ante la Agencia Española de Protección de Datos (aepd.es).",
        "mes": "Política de privacidad completa",
        "torna": "Volver a la prenda",
    },
    "en": {
        "titol": "Privacy on this page",
        "frase": "You can look at the garment without giving any data: we count how often the garment is viewed, not who views it.",
        "no_titol": "What we do not record",
        "no": ["Not your name, phone number or email (unless you write them to us).",
               "Not your location, no cookies and no identifier of your phone.",
               "Your IP address is only used for a moment to prevent abuse and is not stored."],
        "temps_titol": "How long",
        "temps": "After {dies} days the records stop being individual: the visit code is deleted and only counts per garment and day remain.",
        "resp_titol": "Who is responsible",
        "resp": "The data on this page belongs to {marca}, which is the controller. Hebra serves the page on behalf of {marca}, under a contract that forbids it from using the data for anything else.",
        "drets": "To exercise your rights (access, erasure, objection...) or for any question, write to {correu}. You can also complain to the Spanish Data Protection Agency (aepd.es).",
        "mes": "Full privacy policy",
        "torna": "Back to the garment",
    },
    "fr": {
        "titol": "Confidentialité de cette page",
        "frase": "Vous pouvez consulter l'article sans donner aucune donnée : nous comptons combien de fois l'article est consulté, pas qui le consulte.",
        "no_titol": "Ce que nous n'enregistrons pas",
        "no": ["Ni votre nom, ni votre téléphone, ni votre e-mail (sauf si vous nous les écrivez).",
               "Ni votre position, ni aucun cookie, ni aucun identifiant de votre téléphone.",
               "L'adresse IP n'est utilisée qu'un instant pour éviter les abus et n'est pas conservée."],
        "temps_titol": "Durée de conservation",
        "temps": "Après {dies} jours, les enregistrements ne sont plus individuels : le code de visite est supprimé et il ne reste que des décomptes par article et par jour.",
        "resp_titol": "Qui est responsable",
        "resp": "Les données de cette page appartiennent à {marca}, qui en est responsable. Hebra sert la page pour le compte de {marca}, avec un contrat qui lui interdit de les utiliser à d'autres fins.",
        "drets": "Pour exercer vos droits (accès, effacement, opposition...) ou pour toute question, écrivez à {correu}. Vous pouvez aussi saisir l'Agence espagnole de protection des données (aepd.es).",
        "mes": "Politique de confidentialité complète",
        "torna": "Retour à l'article",
    },
}

_QUE = {
    "botiga": {
        "ca": ("Què registrem", ["Quina peça s'ha consultat (model, color i talla), quan, en quin idioma i, si és a la botiga, en quina.",
                                 "Quines seccions obres (per exemple, l'origen).",
                                 "Si tu ho tries: la talla que demanes, si vols que t'atenguin, la cabina o el motiu pel qual no te l'endus.",
                                 "Tot es lliga a un codi aleatori de visita que va a l'adreça de la pàgina, perquè el dependent sàpiga on portar-te la talla. No és una galeta i no el relacionem amb cap altra dada teva."]),
        "es": ("Qué registramos", ["Qué prenda se ha consultado (modelo, color y talla), cuándo, en qué idioma y, si es en la tienda, en cuál.",
                                   "Qué secciones abres (por ejemplo, el origen).",
                                   "Si tú lo eliges: la talla que pides, si quieres que te atiendan, el probador o el motivo por el que no te la llevas.",
                                   "Todo se liga a un código aleatorio de visita que va en la dirección de la página, para que el dependiente sepa dónde llevarte la talla. No es una cookie y no lo relacionamos con ningún otro dato tuyo."]),
        "en": ("What we record", ["Which garment was viewed (style, colour and size), when, in which language and, if in the shop, which shop.",
                                  "Which sections you open (for example, the origin).",
                                  "If you choose to: the size you ask for, whether you want help, the fitting room or why you are not taking it.",
                                  "Everything is linked to a random visit code in the page address, so staff know where to bring your size. It is not a cookie and we do not link it to any other data about you."]),
        "fr": ("Ce que nous enregistrons", ["Quel article a été consulté (modèle, couleur et taille), quand, dans quelle langue et, en boutique, laquelle.",
                                            "Les sections que vous ouvrez (par exemple, l'origine).",
                                            "Si vous le choisissez : la taille demandée, si vous voulez de l'aide, la cabine ou la raison pour laquelle vous ne le prenez pas.",
                                            "Tout est lié à un code de visite aléatoire dans l'adresse de la page, pour que le personnel sache où apporter votre taille. Ce n'est pas un cookie et nous ne le relions à aucune autre donnée vous concernant."]),
    },
    "marca": {
        "ca": ("Què registrem", ["Quina peça s'ha consultat i quan, i quines parts de la pàgina obres o votes.",
                                 "Si tu ho tries («recorda'm» o el teu perfil): un codi aleatori desat al teu mòbil, i la franja d'edat o la zona si les dones. Mai el nom real. Ho pots esborrar quan vulguis amb «Oblida'm».",
                                 "Les fotos i els missatges que tu pugis. Les fotos només surten publicades si {marca} les aprova."]),
        "es": ("Qué registramos", ["Qué prenda se ha consultado y cuándo, y qué partes de la página abres o votas.",
                                   "Si tú lo eliges («recuérdame» o tu perfil): un código aleatorio guardado en tu móvil, y la franja de edad o la zona si las das. Nunca el nombre real. Lo puedes borrar cuando quieras con «Olvídame».",
                                   "Las fotos y los mensajes que tú subas. Las fotos solo se publican si {marca} las aprueba."]),
        "en": ("What we record", ["Which garment was viewed and when, and which parts of the page you open or vote on.",
                                  "If you choose to (\"remember me\" or your profile): a random code stored on your phone, and your age range or area if you give them. Never your real name. You can delete it at any time with \"Forget me\".",
                                  "The photos and messages you upload. Photos are only published if {marca} approves them."]),
        "fr": ("Ce que nous enregistrons", ["Quel article a été consulté et quand, et les parties de la page que vous ouvrez ou votez.",
                                            "Si vous le choisissez (« souviens-toi de moi » ou votre profil) : un code aléatoire enregistré sur votre téléphone, et votre tranche d'âge ou votre zone si vous les donnez. Jamais votre vrai nom. Vous pouvez l'effacer à tout moment avec « Oublie-moi ».",
                                            "Les photos et messages que vous envoyez. Les photos ne sont publiées que si {marca} les approuve."]),
    },
}


def idioma(lang: str | None) -> str:
    return lang if lang in IDIOMES else "ca"


def context(marca: str, correu: str | None, dies: int, lang: str | None, tipus: str = "botiga") -> dict:
    """Textos de la pàgina, ja omplerts amb la marca, el contacte i el termini."""
    i = idioma(lang)
    marca = (marca or "").strip() or "Hebra"
    correu = (correu or "").strip() or CONTACTE_HEBRA
    v = {"marca": marca, "correu": correu, "dies": dies if dies > 0 else 90}
    t = {k: ([x.format(**v) for x in val] if isinstance(val, list) else val.format(**v)) for k, val in _COMU[i].items()}
    que_titol, que = _QUE["marca" if tipus == "marca" else "botiga"][i]
    t["que_titol"], t["que"] = que_titol, [x.format(**v) for x in que]
    t["drets_abans"], _, t["drets_despres"] = t.pop("drets").partition(correu)
    return {"idioma": i, "t": t, "marca": marca, "correu": correu,
            "politica": POLITICA[i]}


def peu(marca: str, lang: str | None) -> dict:
    """Línia curta per al peu de la fitxa: «Sense galetes · Responsable: X · Privacitat»."""
    i = idioma(lang)
    return {
        "ca": {"sense": "Sense galetes i sense demanar-te cap dada.", "resp": "Responsable de les dades", "enllac": "Privacitat"},
        "es": {"sense": "Sin cookies y sin pedirte ningún dato.", "resp": "Responsable de los datos", "enllac": "Privacidad"},
        "en": {"sense": "No cookies and no personal data asked.", "resp": "Data controller", "enllac": "Privacy"},
        "fr": {"sense": "Sans cookies et sans vous demander de données.", "resp": "Responsable des données", "enllac": "Confidentialité"},
    }[i] | {"marca": (marca or "").strip() or "Hebra"}


def torna_segur(torna: str | None) -> str | None:
    """Només enllaços de tornada a una fitxa o a una pàgina de peça d'aquest mateix servidor."""
    if torna and (torna.startswith("/p/") or torna.startswith("/t/")) and "//" not in torna and "\\" not in torna:
        return torna[:300]
    return None
