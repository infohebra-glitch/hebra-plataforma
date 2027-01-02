-- Model de dades del MVP de Hebra.
-- Basat en la secció 3.6 de la "Proposta MVP abans del pilot".
-- Regla de disseny: CAP taula té camps de persona (ni nom, ni correu, ni telèfon,
-- ni identificador de dispositiu). La sessió de la fitxa NFC mai s'uneix amb la compra.
-- SQL estàndard (tipus TEXT/INTEGER/REAL) perquè es pugui portar a PostgreSQL.

-- ---------------------------------------------------------------- Instal·lació
CREATE TABLE IF NOT EXISTS botiga (
    id          TEXT PRIMARY KEY,           -- p. ex. "BCN-01"
    nom         TEXT NOT NULL,
    nivell      TEXT NOT NULL DEFAULT 'cabina' CHECK (nivell IN ('basic', 'cabina', 'experiencia')),
    zona_horaria TEXT NOT NULL DEFAULT 'Europe/Madrid'
);

CREATE TABLE IF NOT EXISTS cabina (
    id          TEXT PRIMARY KEY,           -- p. ex. "BCN-01-C1"
    botiga_id   TEXT NOT NULL REFERENCES botiga(id),
    nom         TEXT NOT NULL,
    veines      TEXT NOT NULL DEFAULT ''    -- ids de cabines veïnes separats per comes
);

CREATE TABLE IF NOT EXISTS antena (
    id          TEXT PRIMARY KEY,           -- p. ex. "R700-1:1" (lector:port)
    cabina_id   TEXT NOT NULL REFERENCES cabina(id),
    port        INTEGER NOT NULL,
    llindar_rssi REAL NOT NULL DEFAULT -60  -- dBm; es calibra al pilot (setmana 0)
);

-- ---------------------------------------------------------------- Catàleg
-- Una fila per variant venible (model + color + talla = un GTIN).
CREATE TABLE IF NOT EXISTS catalog_sku (
    gtin        TEXT PRIMARY KEY,           -- GTIN-14
    model       TEXT NOT NULL,
    color       TEXT NOT NULL,
    talla       TEXT NOT NULL,
    categoria   TEXT NOT NULL,
    preu_eur    REAL,
    variant_shopify TEXT,
    origen_json TEXT                        -- fitxa d'origen (format hebra-origen/0.2) del model
);

-- Peça física: l'etiqueta doble UHF + NFC. L'EPC el llegeix el lector de la cabina;
-- el token NFC és el que porta la URL que obre el mòbil del client.
CREATE TABLE IF NOT EXISTS etiqueta (
    epc         TEXT PRIMARY KEY,           -- URN SGTIN (urn:epc:id:sgtin:...) normalitzat
    nfc_token   TEXT UNIQUE NOT NULL,
    gtin        TEXT NOT NULL REFERENCES catalog_sku(gtin)
);

-- ---------------------------------------------------------------- Sensors i lectures
CREATE TABLE IF NOT EXISTS sensor_event (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    cabina_id   TEXT NOT NULL REFERENCES cabina(id),
    ts          TEXT NOT NULL,              -- ISO 8601 amb zona
    tipus       TEXT NOT NULL CHECK (tipus IN ('porta_tancada', 'porta_oberta', 'presencia_si', 'presencia_no')),
    ref         TEXT                        -- referència única que posa la passarel·la (evita duplicats si reenvia)
);

-- La passarel·la (Raspberry Pi) agrega les lectures crues en finestres curtes
-- (5-10 s) abans d'enviar-les. Retenció curta.
CREATE TABLE IF NOT EXISTS lectura_agregada (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    epc         TEXT NOT NULL,
    antena_id   TEXT NOT NULL REFERENCES antena(id),
    inici       TEXT NOT NULL,
    fi          TEXT NOT NULL,
    n_lectures  INTEGER NOT NULL,
    rssi_max    REAL NOT NULL,
    rssi_mitja  REAL NOT NULL,
    ref         TEXT                        -- referència única que posa la passarel·la (evita duplicats si reenvia)
);
CREATE INDEX IF NOT EXISTS ix_lectura_antena_temps ON lectura_agregada(antena_id, inici);
CREATE INDEX IF NOT EXISTS ix_lectura_epc_temps ON lectura_agregada(epc, inici);
-- Els índexs únics de `ref` es creen a db.inicialitza (la columna s'afegeix a les bases de dades antigues).

-- ---------------------------------------------------------------- Proves
CREATE TABLE IF NOT EXISTS sessio (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    cabina_id   TEXT NOT NULL REFERENCES cabina(id),
    inici       TEXT NOT NULL,
    fi          TEXT NOT NULL,
    grup        TEXT                        -- grup de control del dia ('amb' / 'sense')
);
CREATE INDEX IF NOT EXISTS ix_sessio_cabina_inici ON sessio(cabina_id, inici);

CREATE TABLE IF NOT EXISTS prova (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sessio_id   INTEGER NOT NULL REFERENCES sessio(id),
    epc         TEXT NOT NULL,
    gtin        TEXT,                       -- NULL si l'EPC no és al catàleg
    durada_s    REAL NOT NULL,
    n_lectures  INTEGER NOT NULL,
    rssi_mitja  REAL NOT NULL,
    confianca   TEXT NOT NULL CHECK (confianca IN ('alta', 'mitjana', 'ambigua'))
);
CREATE INDEX IF NOT EXISTS ix_prova_sessio ON prova(sessio_id);

-- Fins on ha arribat el càlcul de proves de cada cabina (hebra/proves.py): només es recalcula
-- el tros afectat per les dades noves. `signatura` canvia si canvia la regla o les antenes.
CREATE TABLE IF NOT EXISTS estat_calcul (
    cabina_id   TEXT PRIMARY KEY REFERENCES cabina(id),
    darrera_lectura_id INTEGER NOT NULL DEFAULT 0,
    darrer_sensor_id   INTEGER NOT NULL DEFAULT 0,
    signatura   TEXT NOT NULL DEFAULT ''
);

-- Darrer senyal de vida de cada passarel·la (hebra/passarella.py): quan ha enviat l'últim lot,
-- quants elements té pendents i quants n'ha rebutjat la plataforma (p. ex. una antena mal configurada).
CREATE TABLE IF NOT EXISTS passarella_estat (
    id          TEXT PRIMARY KEY,           -- nom de la passarel·la ('' si no en diu cap)
    vista       TEXT NOT NULL,
    pendents    INTEGER,
    versio      TEXT,
    desfasament_s INTEGER,              -- rellotge de la passarel·la menys el del servidor
    rebutjats   INTEGER NOT NULL DEFAULT 0,
    darrer_error TEXT,
    darrer_error_ts TEXT
);

-- ---------------------------------------------------------------- Vendes
CREATE TABLE IF NOT EXISTS venda_linia (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    botiga_id   TEXT NOT NULL REFERENCES botiga(id),
    ts          TEXT,                       -- NULL si el CSV només porta data
    data        TEXT NOT NULL,              -- AAAA-MM-DD
    gtin        TEXT NOT NULL,
    quantitat   INTEGER NOT NULL,           -- negativa si és devolució
    import_eur  REAL,
    tiquet_hash TEXT,                       -- tiquet pseudonimitzat (HMAC amb la clau de la marca), mai en clar
    devolucio   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS atribucio (
    prova_id    INTEGER PRIMARY KEY REFERENCES prova(id),
    venda_id    INTEGER UNIQUE NOT NULL REFERENCES venda_linia(id),
    regla       TEXT NOT NULL               -- 'mateix_gtin_hora' | 'mateix_gtin_dia'
);

-- ---------------------------------------------------------------- Grup de control
-- Quin grup té cada dia per a cada experiment. Al MVP l'experiment és "origen":
-- els dies 'amb' la fitxa NFC ensenya l'origen; els dies 'sense', no.
CREATE TABLE IF NOT EXISTS assignacio (
    botiga_id   TEXT NOT NULL REFERENCES botiga(id),
    experiment  TEXT NOT NULL,
    data        TEXT NOT NULL,
    grup        TEXT NOT NULL CHECK (grup IN ('amb', 'sense')),
    PRIMARY KEY (botiga_id, experiment, data)
);

-- ---------------------------------------------------------------- Fitxa NFC
-- sessio_nfc és un id tècnic aleatori que viu només dins la pàgina (camp ocult),
-- sense galetes. No es pot unir amb cap compra ni persona.
CREATE TABLE IF NOT EXISTS esdeveniment_nfc (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sessio_nfc  TEXT NOT NULL,
    ts          TEXT NOT NULL,
    botiga_id   TEXT,
    gtin        TEXT NOT NULL,
    tipus       TEXT NOT NULL,              -- 'obre_fitxa' | 'veu_origen' | 'demana_talla' | 'motiu_no_compra'
    valor       TEXT,                       -- motiu, talla demanada...
    idioma      TEXT NOT NULL,
    grup        TEXT
);

CREATE TABLE IF NOT EXISTS peticio_talla (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sessio_nfc  TEXT NOT NULL,
    botiga_id   TEXT NOT NULL,
    gtin_origen TEXT NOT NULL,              -- la peça que el client té a la mà
    gtin_demanat TEXT NOT NULL,
    talla_demanada TEXT NOT NULL,
    cabina      TEXT,                       -- el client la pot indicar (opcional)
    estat       TEXT NOT NULL DEFAULT 'pendent' CHECK (estat IN ('pendent', 'en_cami', 'lliurada', 'no_disponible')),
    hora_peticio TEXT NOT NULL,
    hora_resolta TEXT,
    disponible  INTEGER                     -- 1/0 segons l'estoc conegut en el moment
);
CREATE INDEX IF NOT EXISTS ix_peticio_botiga_estat ON peticio_talla(botiga_id, estat);
CREATE INDEX IF NOT EXISTS ix_nfc_botiga_ts ON esdeveniment_nfc(botiga_id, ts);
CREATE INDEX IF NOT EXISTS ix_venda_botiga_data ON venda_linia(botiga_id, data);

-- ================================================================ v0.2: plataforma completa
-- (Taules afegides per al tauler de la marca, alertes, estoc, experiments i registre de decisions.)

-- ---------------------------------------------------------------- Usuaris del tauler i de botiga
-- Persones de l'EQUIP de la marca (no clients finals). Contrasenya amb hash (PBKDF2).
CREATE TABLE IF NOT EXISTS usuari (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    correu      TEXT UNIQUE NOT NULL,
    nom         TEXT NOT NULL,
    hash_contrasenya TEXT NOT NULL,
    rol         TEXT NOT NULL CHECK (rol IN ('admin', 'marca', 'botiga')),
    botiga_id   TEXT REFERENCES botiga(id),   -- obligatori per al rol 'botiga'
    actiu       INTEGER NOT NULL DEFAULT 1,
    creat       TEXT NOT NULL
);

-- ---------------------------------------------------------------- Estoc de botiga
CREATE TABLE IF NOT EXISTS estoc (
    botiga_id   TEXT NOT NULL REFERENCES botiga(id),
    gtin        TEXT NOT NULL,
    unitats     INTEGER NOT NULL,
    actualitzat TEXT NOT NULL,
    font        TEXT NOT NULL DEFAULT 'csv',  -- 'csv' | 'shopify'
    PRIMARY KEY (botiga_id, gtin)
);

-- Recompte manual contra lectura RFID (insight 23, precisió d'estoc de la zona).
CREATE TABLE IF NOT EXISTS recompte_estoc (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    botiga_id   TEXT NOT NULL REFERENCES botiga(id),
    data        TEXT NOT NULL,
    gtin        TEXT NOT NULL,
    manual      INTEGER NOT NULL,
    rfid        INTEGER NOT NULL
);

-- ---------------------------------------------------------------- Experiments (grup de control)
-- Generalitza l'"origen" a qualsevol canvi (insight 18). La taula `assignacio` (per dies)
-- ja existeix; `assignacio_model` permet assignar per grups de models.
CREATE TABLE IF NOT EXISTS experiment (
    id          TEXT PRIMARY KEY,               -- p. ex. "origen-2026-11"
    botiga_id   TEXT NOT NULL REFERENCES botiga(id),
    variable    TEXT NOT NULL,                  -- 'origen' | 'preu' | 'exposicio' | 'peticio_talla' | 'altre'
    hipotesi    TEXT NOT NULL,
    unitat      TEXT NOT NULL DEFAULT 'dia' CHECK (unitat IN ('dia', 'model')),
    inici       TEXT NOT NULL,
    fi          TEXT NOT NULL,
    proves_minimes INTEGER NOT NULL DEFAULT 30,
    estat       TEXT NOT NULL DEFAULT 'actiu' CHECK (estat IN ('previst', 'actiu', 'tancat'))
);

CREATE TABLE IF NOT EXISTS assignacio_model (
    experiment  TEXT NOT NULL REFERENCES experiment(id),
    model       TEXT NOT NULL,
    grup        TEXT NOT NULL CHECK (grup IN ('amb', 'sense')),
    PRIMARY KEY (experiment, model)
);

-- ---------------------------------------------------------------- Registre de decisions (informe D)
CREATE TABLE IF NOT EXISTS decisio (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    botiga_id   TEXT REFERENCES botiga(id),
    creada      TEXT NOT NULL,
    titol       TEXT NOT NULL,
    descripcio  TEXT NOT NULL DEFAULT '',
    insight     TEXT,                           -- clau de l'insight que la motiva (p. ex. 'molt_provat_poc_venut')
    model       TEXT,
    responsable TEXT,                           -- rol: CEO, PROD, BOT, MKT, SOST
    data_limit  TEXT,
    estat       TEXT NOT NULL DEFAULT 'proposada' CHECK (estat IN ('proposada', 'acceptada', 'feta', 'descartada')),
    experiment_id TEXT REFERENCES experiment(id),
    resultat    TEXT                            -- què ha passat després (text), s'omple al mensual
);

-- ---------------------------------------------------------------- Peces abandonades (insight 13 i alerta)
CREATE TABLE IF NOT EXISTS peca_abandonada (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    epc         TEXT NOT NULL,
    cabina_id   TEXT NOT NULL REFERENCES cabina(id),
    detectada   TEXT NOT NULL,                  -- quan es compleix la regla (30 min sense tornar a sala ni vendre's)
    resolta     TEXT,
    UNIQUE (epc, cabina_id, detectada)
);

-- ---------------------------------------------------------------- Pilot (informe F)
CREATE TABLE IF NOT EXISTS pilot (
    botiga_id   TEXT PRIMARY KEY REFERENCES botiga(id),
    inici       TEXT NOT NULL,                  -- setmana 0 (instal·lació)
    fi          TEXT NOT NULL,
    criteris_json TEXT NOT NULL DEFAULT '[]',   -- [{"id","descripcio","metrica","objectiu","comparador"}]
    taxa_error_observacio REAL                  -- de la comparació amb l'observació manual
);

-- Observació manual per calibrar (setmana 0): què ha vist una persona a la cabina.
CREATE TABLE IF NOT EXISTS observacio_manual (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    cabina_id   TEXT NOT NULL REFERENCES cabina(id),
    inici       TEXT NOT NULL,
    fi          TEXT NOT NULL,
    gtin        TEXT NOT NULL,
    nota        TEXT
);

-- ---------------------------------------------------------------- Altres
-- Configuració per botiga: marge brut per peça, quota, Shopify...  (clau-valor)
CREATE TABLE IF NOT EXISTS parametre (
    botiga_id   TEXT NOT NULL,                  -- '*' = per defecte per a totes
    clau        TEXT NOT NULL,
    valor       TEXT NOT NULL,
    PRIMARY KEY (botiga_id, clau)
);

-- ================================================================ v0.3 D-E: estoc parat, tasques, informes programats
-- (docs/ESPECIFICACIO-v3.md, seccions D i E.)

-- Tasques de botiga (D.1): el que la botiga ha de fer, sovint creat des d'un suggeriment d'estoc parat.
CREATE TABLE IF NOT EXISTS tasca (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    botiga_id   TEXT NOT NULL REFERENCES botiga(id),
    tipus       TEXT NOT NULL CHECK (tipus IN ('traspassar', 'moure_a_sala', 'promocio', 'retornar', 'revisar',
                                               'recompte', 'altre')),
    titol       TEXT NOT NULL,
    detall      TEXT NOT NULL DEFAULT '',
    gtin        TEXT,
    unitats     INTEGER,
    botiga_desti TEXT REFERENCES botiga(id),     -- només per a 'traspassar'
    estat       TEXT NOT NULL DEFAULT 'pendent' CHECK (estat IN ('pendent', 'feta', 'descartada')),
    creada      TEXT NOT NULL,
    creada_per  INTEGER REFERENCES usuari(id),
    feta        TEXT,                            -- quan s'ha tancat (feta o descartada)
    feta_per    INTEGER REFERENCES usuari(id)
);
CREATE INDEX IF NOT EXISTS ix_tasca_botiga_estat ON tasca(botiga_id, estat);

-- Programació d'informes (E.1). botiga_id NULL = informe de totes les botigues.
CREATE TABLE IF NOT EXISTS programacio_informe (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    botiga_id   TEXT REFERENCES botiga(id),
    tipus       TEXT NOT NULL CHECK (tipus IN ('diari', 'setmanal', 'mensual', 'temporada', 'pilot', 'mango')),
    actiu       INTEGER NOT NULL DEFAULT 1,
    dia_setmana INTEGER CHECK (dia_setmana BETWEEN 0 AND 6),   -- setmanal (0 = dilluns)
    dia_mes     INTEGER CHECK (dia_mes BETWEEN 1 AND 28),      -- mensual
    data        TEXT,                                          -- temporada, pilot, mango (una vegada)
    hora        TEXT NOT NULL DEFAULT '08:00',                 -- HH:MM, hora local de la botiga
    destinataris TEXT NOT NULL DEFAULT '[]',                   -- JSON: correus de l'EQUIP de la marca
    creada      TEXT NOT NULL,
    darrera_execucio TEXT                                      -- ocurrència programada generada per última vegada
);

-- Informes lliurats (E.1): instantània JSON de cada informe generat.
CREATE TABLE IF NOT EXISTS informe_lliurat (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    programacio_id INTEGER REFERENCES programacio_informe(id) ON DELETE SET NULL,
    botiga_id   TEXT REFERENCES botiga(id),
    tipus       TEXT NOT NULL,
    des         TEXT NOT NULL,
    fins        TEXT NOT NULL,
    generat     TEXT NOT NULL,
    dades_json  TEXT NOT NULL,
    enviat_a    TEXT NOT NULL DEFAULT '[]',
    estat_enviament TEXT NOT NULL DEFAULT 'no_enviat' CHECK (estat_enviament IN ('no_enviat', 'enviat', 'error')),
    error       TEXT
);
CREATE INDEX IF NOT EXISTS ix_informe_lliurat_generat ON informe_lliurat(generat);

-- ================================================================ v0.3 A-C: fitxa configurable, assistència, sessions
-- Configuració de la fitxa NFC (A.1). botiga_id = '*' és la general; la d'una botiga és parcial
-- (només els camps que canvien). Formes i validació a hebra/fitxa_config.py.
CREATE TABLE IF NOT EXISTS config_fitxa (
    botiga_id   TEXT PRIMARY KEY,
    config_json TEXT NOT NULL,
    actualitzada TEXT NOT NULL
);

-- Contingut propi de la marca per model i idioma (A.2); passa per davant de catalog_sku.origen_json.
CREATE TABLE IF NOT EXISTS contingut_model (
    model       TEXT NOT NULL,
    idioma      TEXT NOT NULL,
    camps_json  TEXT NOT NULL,
    actualitzat TEXT NOT NULL,
    PRIMARY KEY (model, idioma)
);

-- Assistència des de la fitxa (A.4): peticio_talla.tipus ('talla' | 'assistencia') s'afegeix amb
-- ALTER TABLE a db.inicialitza (SQLite no canvia taules existents amb CREATE TABLE IF NOT EXISTS).
-- Una petició d'assistència té gtin_demanat = gtin_origen i talla_demanada = ''.

-- ================================================================ v0.3 F: integracions
-- Connexions amb Shopify, Square o fitxers CSV per URL (hebra/integracions/). El testimoni d'accés
-- es desa xifrat (Fernet, clau derivada de HEBRA_SECRET) i mai surt per l'API.
CREATE TABLE IF NOT EXISTS integracio (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    botiga_id   TEXT REFERENCES botiga(id),     -- NULL = tota la marca
    proveidor   TEXT NOT NULL CHECK (proveidor IN ('shopify', 'square', 'csv_url')),
    config_json TEXT NOT NULL DEFAULT '{}',     -- domini, ubicació, noms d'opció, URL... (res secret)
    secret_xifrat TEXT,
    actiu       INTEGER NOT NULL DEFAULT 1,
    abast       TEXT NOT NULL DEFAULT '["cataleg","vendes","estoc"]',  -- JSON
    interval_min INTEGER NOT NULL DEFAULT 60,   -- mínim 15
    darrera_sync TEXT,                          -- inici de la darrera sincronització bona
    estat       TEXT NOT NULL DEFAULT 'mai' CHECK (estat IN ('ok', 'error', 'mai')),
    missatge    TEXT,
    creada      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_registre (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    integracio_id INTEGER NOT NULL REFERENCES integracio(id) ON DELETE CASCADE,
    inici       TEXT NOT NULL,
    fi          TEXT,
    estat       TEXT NOT NULL CHECK (estat IN ('en_curs', 'ok', 'error')),
    resum_json  TEXT,
    error       TEXT
);
CREATE INDEX IF NOT EXISTS ix_sync_registre ON sync_registre(integracio_id, inici);

-- ================================================================ v0.5: imatges de les peces
-- Foto de cada model (i, si cal, de cada color) que veu el client a la fitxa NFC i la marca al tauler
-- (hebra/imatges.py). color = '' vol dir «per a tots els colors del model». La plataforma la serveix
-- des del seu domini a /imatges/peca/<clau>; sense imatge es mostra una silueta (hebra/siluetes.py).
CREATE TABLE IF NOT EXISTS imatge_peca (
    clau        TEXT NOT NULL UNIQUE,       -- identificador públic (hash de model + color)
    model       TEXT NOT NULL,
    color       TEXT NOT NULL DEFAULT '',
    mime        TEXT NOT NULL,
    dades       BLOB NOT NULL,
    font        TEXT NOT NULL DEFAULT 'pujada',   -- 'pujada' | 'url' | 'shopify' | 'cataleg'
    url_origen  TEXT,
    versio      TEXT NOT NULL,
    actualitzada TEXT NOT NULL,
    PRIMARY KEY (model, color)
);

-- v0.6: més fotos del mateix model (detall, posada...). La foto principal continua a `imatge_peca`;
-- aquestes surten després, a la galeria de la fitxa NFC. `fons`: color de les vores si la foto té
-- un fons llis (es mostra sencera sobre aquest color); '' si és una foto ambientada (s'omple el marc).
CREATE TABLE IF NOT EXISTS imatge_galeria (
    clau        TEXT PRIMARY KEY,           -- identificador públic aleatori
    model       TEXT NOT NULL,
    ordre       INTEGER NOT NULL DEFAULT 0,
    mime        TEXT NOT NULL,
    dades       BLOB NOT NULL,
    fons        TEXT,
    versio      TEXT NOT NULL,
    actualitzada TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_imatge_galeria_model ON imatge_galeria(model, ordre);

-- v0.7: quins gràfics vol la marca a cada tipus d'informe, i en quin ordre. Sense fila: tots.
CREATE TABLE IF NOT EXISTS config_informe (
    tipus        TEXT PRIMARY KEY,
    grafics_json TEXT NOT NULL,                 -- ["proves_compres_dia", "mapa_peces", ...]
    actualitzat  TEXT NOT NULL
);

-- v0.7: col·leccions (temporades) de la marca, per comparar-les entre elles.
CREATE TABLE IF NOT EXISTS colleccio (
    id     INTEGER PRIMARY KEY,
    nom    TEXT NOT NULL,
    des    TEXT NOT NULL,                       -- AAAA-MM-DD
    fins   TEXT NOT NULL,
    lot_prova INTEGER NOT NULL DEFAULT 0        -- 1 = creada pel lot de prova (s'esborra amb ell)
);

-- v0.7: condicions d'un dia a una botiga (pluja, calor, festiu, rebaixes...), per filtrar i comparar.
-- Ara les marca la botiga o la marca; més endavant es podran omplir soles (meteorologia).
CREATE TABLE IF NOT EXISTS condicio_dia (
    botiga_id  TEXT NOT NULL,
    data       TEXT NOT NULL,                   -- AAAA-MM-DD
    condicio   TEXT NOT NULL,
    PRIMARY KEY (botiga_id, data, condicio)
);

-- ================================================================ v0.9: devolucions online
-- El que diu el client de la botiga en línia quan torna una peça, per comparar-ho amb el que diu
-- (o fa) al provador. Mai dades de cap persona: data, GTIN, unitats i el motiu (hebra/devolucions.py).
-- Una instal·lació per marca: les devolucions són de tota la marca, no d'una botiga física.
CREATE TABLE IF NOT EXISTS devolucio_online (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ref         TEXT UNIQUE NOT NULL,           -- empremta HMAC de la línia: tornar a pujar el fitxer no duplica
    data        TEXT NOT NULL,                  -- AAAA-MM-DD de la devolució
    gtin        TEXT NOT NULL,
    quantitat   INTEGER NOT NULL DEFAULT 1,
    codi        TEXT NOT NULL DEFAULT '',       -- motiu tal com el dona la marca (codi o text curt, net)
    motiu_comentari TEXT,                       -- categoria deduïda del comentari (el comentari no es desa mai)
    sentit_comentari TEXT,                      -- 'petita' | 'gran' deduït del comentari
    lot_prova   INTEGER NOT NULL DEFAULT 0      -- 1 = dades del lot de prova (s'esborren amb ell)
);
CREATE INDEX IF NOT EXISTS ix_devolucio_data ON devolucio_online(data);

-- Com es tradueix cada motiu de la marca a les categories del provador. `manual` = 1 si l'ha triat la marca.
CREATE TABLE IF NOT EXISTS devolucio_mapa (
    codi        TEXT PRIMARY KEY,
    motiu       TEXT NOT NULL,
    sentit      TEXT,                           -- 'petita' | 'gran' | NULL
    manual      INTEGER NOT NULL DEFAULT 0
);

-- v0.9: peces de demo fetes amb `hebra-admin demo-peca` (p. ex. el polo). Es recorden perquè recarregar
-- el lot de prova les torni a crear soles, amb les mateixes fotos i el mateix enllaç NFC (l'adhesiu no canvia).
CREATE TABLE IF NOT EXISTS demo_peca_desada (
    nou_model      TEXT PRIMARY KEY,
    model_antic    TEXT NOT NULL,
    peca_json      TEXT NOT NULL,
    fet_a          TEXT,
    botiga_id      TEXT NOT NULL DEFAULT 'PROVA-01',
    etiquetes_json TEXT NOT NULL DEFAULT '[]'   -- [{talla, nfc_token, nfc_uid, nfc_ctr, nfc_ctr_simulat, nfc_simulat}]
);

-- ================================================================ v0.9: marques sense botiga (només NFC)
-- Marques petites que venen per Instagram, fires o botigues d'altres (Briss, Nòmada Pirineu...).
-- Totes viuen a la mateixa instal·lació, cadascuna amb el seu accés; el «cervell» (només admin)
-- les veu totes juntes. Vegeu docs/MARQUES-SENSE-BOTIGA.md.
CREATE TABLE IF NOT EXISTS marca (
    id          TEXT PRIMARY KEY,            -- slug: "briss", "nomada"
    nom         TEXT NOT NULL,
    config_json TEXT NOT NULL,               -- colors, blocs de la pàgina, camps propis, idiomes, votació...
    prova       INTEGER NOT NULL DEFAULT 0,  -- 1 = dades de prova (no compten al cervell)
    creada      TEXT NOT NULL
);

-- Persones de l'equip de la marca (no clientes). Accés només al seu espai.
CREATE TABLE IF NOT EXISTS marca_usuari (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    marca_id    TEXT NOT NULL REFERENCES marca(id),
    correu      TEXT UNIQUE NOT NULL,
    nom         TEXT NOT NULL,
    hash_contrasenya TEXT NOT NULL,
    versio_sessio INTEGER NOT NULL DEFAULT 0,
    actiu       INTEGER NOT NULL DEFAULT 1,
    creat       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS marca_model (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    marca_id    TEXT NOT NULL REFERENCES marca(id),
    nom         TEXT NOT NULL,
    colleccio   TEXT NOT NULL DEFAULT '',    -- drop o col·lecció
    unitats     INTEGER,                     -- peces del drop (per al «12 de 40»)
    historia    TEXT NOT NULL DEFAULT '',
    composicio  TEXT NOT NULL DEFAULT '',
    camps_json  TEXT NOT NULL DEFAULT '{}',  -- valors dels camps propis de la marca
    imatge_id   INTEGER,
    actiu       INTEGER NOT NULL DEFAULT 1,
    creat       TEXT NOT NULL
);

-- Una peça física = una etiqueta NFC amb un enllaç únic /t/{token}.
CREATE TABLE IF NOT EXISTS marca_peca (
    token       TEXT PRIMARY KEY,
    marca_id    TEXT NOT NULL REFERENCES marca(id),
    model_id    INTEGER REFERENCES marca_model(id),
    numero      INTEGER,
    canal       TEXT,                        -- instagram | fira | botiga | web | altres
    lloc        TEXT,                        -- nom de la fira, refugi o botiga
    estat       TEXT NOT NULL DEFAULT 'lliure' CHECK (estat IN ('lliure', 'activa', 'venuda', 'baixa')),
    origen      TEXT NOT NULL DEFAULT 'demanda',  -- demanda (gravada des del mòbil) | lot (ja gravada)
    creada      TEXT NOT NULL,
    activada    TEXT,
    venuda      TEXT,
    preu_eur    REAL,
    regal_missatge TEXT,
    regal_clienta TEXT                       -- qui l'ha escrit (no li ensenyem a ella)
);
CREATE INDEX IF NOT EXISTS ix_marca_peca_marca ON marca_peca(marca_id, estat);

-- Clienta: identificador aleatori guardat al seu mòbil NOMÉS si ella ho accepta
-- («recorda'm», o en fer una acció voluntària). Sense nom real, correu ni telèfon.
CREATE TABLE IF NOT EXISTS marca_clienta (
    id          TEXT PRIMARY KEY,
    marca_id    TEXT NOT NULL REFERENCES marca(id),
    alies       TEXT,
    franja_edat TEXT,
    genere      TEXT,
    zona        TEXT,
    creada      TEXT NOT NULL,
    consentiment TEXT NOT NULL
);

-- Tot el que passa a la pàgina de la peça, amb el mateix format per a totes les marques.
CREATE TABLE IF NOT EXISTS marca_event (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    marca_id    TEXT NOT NULL REFERENCES marca(id),
    token       TEXT,
    clienta_id  TEXT,
    visita      TEXT,                        -- id tècnic de la visita (dins la pàgina, sense galeta)
    tipus       TEXT NOT NULL,               -- toc | bloc | vot | foto | regal_escrit | regal_vist | perfil | cim | reparacio | activa | venda
    valor       TEXT,
    ts          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_marca_event ON marca_event(marca_id, ts);
CREATE INDEX IF NOT EXISTS ix_marca_event_clienta ON marca_event(clienta_id);

-- Fotos (de clientes, logo, models). Les de clientes surten públiques quan la marca les aprova.
CREATE TABLE IF NOT EXISTS marca_imatge (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    marca_id    TEXT NOT NULL REFERENCES marca(id),
    tipus       TEXT NOT NULL CHECK (tipus IN ('clienta', 'logo', 'model')),
    token       TEXT,
    clienta_id  TEXT,
    text        TEXT,
    estat       TEXT NOT NULL DEFAULT 'pendent' CHECK (estat IN ('pendent', 'aprovada', 'rebutjada')),
    dades       BLOB NOT NULL,
    mime        TEXT NOT NULL,
    ts          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_marca_imatge ON marca_imatge(marca_id, tipus, estat);

-- Entrades que la clienta afegeix a la peça: cims del quadern, peticions de reparació.
CREATE TABLE IF NOT EXISTS marca_entrada (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    marca_id    TEXT NOT NULL REFERENCES marca(id),
    token       TEXT NOT NULL,
    clienta_id  TEXT,
    tipus       TEXT NOT NULL CHECK (tipus IN ('cim', 'reparacio')),
    text        TEXT NOT NULL,
    estat       TEXT NOT NULL DEFAULT 'oberta',
    ts          TEXT NOT NULL
);

-- ============================================================ v0.10: pàgina pròpia de cada disseny
-- La marca envia què vol explicar i tot el material (fotos, vídeos, PDF, enllaços); l'equip de Hebra
-- prepara la pàgina i la publica a totes les peces d'aquell disseny, o a una peça concreta.
CREATE TABLE IF NOT EXISTS marca_encarrec (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    marca_id    TEXT NOT NULL REFERENCES marca(id),
    model_id    INTEGER REFERENCES marca_model(id),
    token       TEXT,                        -- si és per a una peça concreta
    text        TEXT NOT NULL,               -- què vol que expliqui la pàgina
    enllacos    TEXT,                        -- vídeos llargs, Drive, WeTransfer...
    estat       TEXT NOT NULL DEFAULT 'rebut' CHECK (estat IN ('rebut', 'preparant', 'publicat', 'arxivat')),
    nota_hebra  TEXT,                        -- missatge de l'equip de Hebra a la marca
    creat       TEXT NOT NULL,
    actualitzat TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_marca_encarrec ON marca_encarrec(marca_id, estat);

CREATE TABLE IF NOT EXISTS marca_material (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    encarrec_id INTEGER NOT NULL REFERENCES marca_encarrec(id),
    marca_id    TEXT NOT NULL REFERENCES marca(id),
    nom         TEXT NOT NULL,
    mime        TEXT NOT NULL,
    mida        INTEGER NOT NULL,
    dades       BLOB NOT NULL,
    ts          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_marca_material ON marca_material(encarrec_id);

-- La pàgina feta: per a un disseny (totes les seves peces) o per a una peça (té prioritat).
CREATE TABLE IF NOT EXISTS marca_landing (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    marca_id    TEXT NOT NULL REFERENCES marca(id),
    model_id    INTEGER REFERENCES marca_model(id),
    token       TEXT,
    titol       TEXT NOT NULL DEFAULT '',
    subtitol    TEXT NOT NULL DEFAULT '',
    portada_id  INTEGER,
    seccions    TEXT NOT NULL DEFAULT '[]',  -- [{"titol", "text", "imatge_id"}]
    galeria     TEXT NOT NULL DEFAULT '[]',  -- [imatge_id, ...]
    estat       TEXT NOT NULL DEFAULT 'esborrany' CHECK (estat IN ('esborrany', 'publicada')),
    encarrec_id INTEGER REFERENCES marca_encarrec(id),
    actualitzada TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_marca_landing_model ON marca_landing(model_id) WHERE token IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ux_marca_landing_token ON marca_landing(token) WHERE token IS NOT NULL;

CREATE TABLE IF NOT EXISTS marca_landing_imatge (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    marca_id    TEXT NOT NULL REFERENCES marca(id),
    dades       BLOB NOT NULL,
    mime        TEXT NOT NULL,
    ts          TEXT NOT NULL
);
