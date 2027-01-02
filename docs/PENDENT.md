# Què falta i què cal decidir

## Per revisar amb el Xavier

1. **Interfície del R700**: la passarel·la (`hebra_passarella/lector.py`) fa servir l'API REST d'Impinj (IoT Device Interface) i el flux HTTP de línies JSON. **Està provada contra un lector fals, no contra un R700 real.** Cal comprovar al Swagger del lector: camins (v0 o v1), mètodes, si el flux és `GET /api/v1/data/stream`, i el format exacte de l'esdeveniment. Tot és configurable a `passarella.toml`.
2. **Passarel·la (Raspberry Pi)**: feta (`hebra_passarella/`): lector, sensors GPIO, agregació cada 10 s, cua de 7 dies i enviament. Falta provar-la amb maquinari: cablejat dels sensors, comportament del radar LD2410C, rebots del contacte de porta. El filtre per prefix d'EPC es fa a la Raspberry; es podria passar al lector (filtres del preset).
3. **Calibratge** amb la prova de laboratori de 20 peces: llindar RSSI per antena, temps mínim (60 s?), lectures mínimes, marges de confiança. Tot és configurable per variables d'entorn; el llindar és per antena a la taula `antena`.
4. **Les etiquetes són SGTIN-96?** Si no, cal omplir la taula `etiqueta` (EPC → GTIN) des del dossier de la marca.
5. **Tecnologia**: SQLite val per al pilot d'una botiga. Per a més botigues, PostgreSQL. Revisar si FastAPI + plantilles al servidor li sembla bé.

## Funcionalitat pendent

- **v0.5 (26-11-2026, després de la reunió amb Mango)**: foto de cada peça a la fitxa NFC i al tauler (pujada, URL, catàleg CSV `imatge_url` o Shopify; silueta de la categoria si no n'hi ha), «Combina amb» automàtic amb el que es prova junt, i el Panorama del Resum (embut, mapa de calor dia × hora, conversió per categoria, temps a la cabina, peces per sessió, galeria de peces). Falta: foto per color a la pantalla d'imatges (ara una per model), connectar Square/altres TPV a les imatges, i decidir si la galeria mostra també ingressos.
- **Insight 19 («Combina amb» mesurat)** i **20 (venda recuperada en línia)**: fora del MVP segons la Proposta; el 20 depèn d'«Envia'm la llista», en suspens fins que l'advocat ho validi.
- **Devolucions de Shopify**: la sincronització importa comandes i estoc, però encara no els reemborsaments.
- **Gestió de botigues, cabines i antenes** des del tauler (ara: `python -m hebra.admin`).
- **Alertes en directe amb diversos processos**: el bus d'alertes és en memòria; cal un sol procés `uvicorn`. Per escalar, Redis o PostgreSQL LISTEN/NOTIFY.
- **Revisió tècnica (nov. 2026)**: el recàlcul de proves ja és incremental (8 setmanes: de 81 s a 0,2 s per passada, mateix resultat que el recàlcul complet; `python -m hebra.admin processa` i `/api/v1/processa?tot=1` ho fan tot). Les lectures i els sensors de la passarel·la porten un `ref` i un lot repetit no es compta dues vegades. L'estat de les passarel·les (`passarelles` a l'estat del sistema) avisa si una passarel·la no s'ha vist en 10 minuts o té el rellotge desfasat.
- **Allotjament i còpies (18-11-2026)**: preparat. Ordinador propi (Raspberry Pi 5 del pilot o un ordinador sempre engegat) + Cloudflare Tunnel (gratuït, sense obrir ports) a `plataforma.hebraia.com`, script d'instal·lació i d'actualització, còpia diària comprovada i xifrada a Google Drive, avís a l'estat del sistema ([`docs/ALLOTJAMENT.md`](ALLOTJAMENT.md)). Oracle Cloud gratuït descartat (sense capacitat a Madrid). Falta fer-ho de veritat: passar els DNS de `hebraia.com` a Cloudflare, instal·lar-ho, configurar Drive i provar una restauració.
- **Prova amb el R700 real**: preparada amb `python3 -m hebra_passarella.diagnosi` i el protocol [`docs/PROVA-R700.md`](PROVA-R700.md). La fa qui tingui el maquinari.
- **Encara pendent després de la revisió**: una instal·lació per marca (no hi ha multi-marca), un sol procés (l'SSE és en memòria) i fer servir `HEBRA_ENTORN=produccio` amb claus pròpies.
- **Notificacions push** al mòbil del dependent amb la pantalla bloquejada (ara: la pàgina oberta rep les alertes en directe, amb so i vibració).

## Comparació amb el manual del client (doc 18, 06-11)

**Fet tal com ho diu el manual:** web del dependent amb les tres alertes (petició de talla, talla esgotada demanada, peces oblidades), panell de la marca amb les pantalles de la taula 12.2 (inclòs l'estat del sistema), els 7 informes (A-G, imprimibles en PDF des del navegador), usuaris personals per a la marca i un usuari per botiga, Shopify cada hora, retenció de dades, insights 1-18 i 21-25.

**El manual promet coses que el codi encara no fa** (o es treuen del manual o es fan):
- **Resum diari per correu** (13.2): ara només és al panell (`/app/informes/diari`). Cal un servei de correu.
- **Filtres** de cabina, categoria, model, talla i grup de control al panell (12.3): ara només botiga i període; la fitxa de cada peça i les pantalles de talles i origen ja ho desglossen.
- **«Pendent de vendes»** a la conversió del dia (12.4) quan les vendes encara no han arribat.
- **Observació manual i informe de qualitat de lectura** (8.4.2, 8.4.4): la taula `observacio_manual` existeix i l'informe final declara la taxa d'error, però no hi ha pantalla per entrar el full ni l'informe d'una pàgina de la setmana 1.
- **Etiquetes de recanvi i devolucions** (7.5, 7.7): es donen d'alta amb `python -m hebra.admin etiquetes`; no hi ha pantalla, i Shopify no importa els reemborsaments.
- **Alta i baixa d'usuaris**: el manual diu que ho fa Hebra (suport), i és així (`hebra.admin usuari` o l'API `/api/v2/usuaris`); no hi ha pantalla al tauler.

## Privacitat i còpies (v0.11, 02-01-2027)

Fet (accions tècniques del doc 35, C.3):
- **#13** Tiquets i comandes pseudonimitzats amb HMAC-SHA256 i la clau de la marca (`HEBRA_SAL_TIQUET`, obligatòria en producció). Les empremtes antigues es converteixen soles en arrencar (`hebra/pseudonim.py`).
- **#14** Fitxa NFC i pàgina de la peça: passats `HEBRA_RETENCIO_NFC_DIES` (90) s'esborra el codi de visita i l'hora queda en el dia; només en queden recomptes per peça i dia (`retencio.anonimitza_nfc`).
- **#16** Correu de benvinguda amb la informació de privacitat en crear un compte (API, Cervell i `hebra-admin usuari --url`). Cal el correu (SMTP) configurat; mai porta la contrasenya.
- **#17** Pàgina `/privacitat` (i `/privacitat/m/<marca>`) amb el nom i el correu de privacitat de la marca, enllaçada des del peu de la fitxa i de la pàgina de la peça. El correu es posa a «Fitxa NFC › Aparença».
- Prova de restauració automàtica cada dilluns i en cada actualització (`hebra-admin prova-restauracio`).
- **#12** El servei web ja no desa el registre d'accessos (`--no-access-log`): ni IP ni adreces amb el codi de visita als registres del servidor.

Encara pendent: el correu de privacitat propi de Briss i Nòmada (ara surt clientes@hebraia.com), la prova de consentiment de la newsletter (#15, és a la web). De Cloudflare (túnel), el que diu la política ja és correcte.

## Abans de posar-ho davant d'una botiga real

- `HEBRA_ENTORN=produccio`, `HEBRA_SECRET`, `HEBRA_COOKIE_SECURE=1`, claus i contrasenyes noves, i només HTTPS.
- Crear els usuaris reals (`python -m hebra.admin usuari ...`) i no fer servir l'usuari bàsic de `/botiga/*`.
- Revisió de l'advocat: avaluació d'impacte, textos de privacitat de la fitxa, retenció (`HEBRA_RETENCIO_DIES`).
- Còpies de seguretat diàries amb destí fora del servidor configurat (`HEBRA_COPIES_DESTI`) i una restauració provada.

## Notes sobre les dades de prova

- `dades/origen-prova.json` és una còpia del fitxer del prototip del provador. **Els GTIN del fitxer tenen el dígit de control malament**: la importació fa servir el GTIN que surt de l'EPC i ho avisa al registre.
- Els GTIN de les talles que no són la de la peça es generen sumant 1000 a la referència del model. És una convenció només per a les dades de prova.
- El simulador posa el paràmetre `dades_simulades = 1` i tots els informes avisen que les dades són simulades.
- El simulador inventa una conversió per categoria (el vestit «es prova i no es ven») i un efecte de l'origen de +6 punts, per veure com ho detecta l'informe. **No són resultats.**
