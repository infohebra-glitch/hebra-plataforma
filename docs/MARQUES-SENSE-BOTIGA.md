# Marques sense botiga (v0.9)

Espai per a marques que venen sense botiga física (Briss per Instagram, Nòmada Pirineu online, fires i punts de venda), només amb l'etiqueta NFC.

## Rutes
- `/t/<token>`: pàgina de la peça que veu la clienta en tocar l'etiqueta (ca/es/en/fr segons la marca).
- `/m/entra`: accés de cada marca. `/m/<marca>/`: Resum, Peces, Activar, Comunitat, Clientes, Històric, El meu espai.
- `/cervell/`: totes les marques juntes, només per a l'usuari admin del tauler (`/cervell/entra`). Exportació CSV pseudonimitzada.

## Etiquetes
- **Buides (sota demanda)**: a «Activar», la marca tria model i número; surt l'enllaç i, a Chrome d'Android, el botó per gravar-lo amb Web NFC. Si no, l'enllaç per copiar a NFC Tools.
- **Ja gravades (lot)**: es genera un CSV d'enllaços per a fàbrica. Quan algú de la marca toca una etiqueta lliure, li surt el formulari d'activació.

## Privacitat
- Cap galeta fins que la clienta ho vol («recorda'm», vot, foto, perfil, regal, entrada). Codi a l'atzar, sense nom ni correu.
- Menors de 14: no es guarda cap dada de perfil. «Esborra les meves dades» ho treu tot.
- Els tocs de l'equip de la marca i de l'admin no compten.
- Les fotos de clientes només es publiquen quan la marca les aprova.

## Posar-ho en marxa
1. `desplegament/actualitza.sh` al servidor. En arrencar es creen els espais `briss` i `nomada`.
2. Entrar a `/cervell/entra` amb l'usuari admin i, a «Espais i accessos», crear l'accés de cada marca.
3. Opcional: «Crea una marca de prova» per veure el tauler amb dades simulades (no compta a les xifres).

## Pàgina pròpia de cada disseny (v0.10)
- La marca, a **Pàgines**, tria un disseny i ens envia què vol que expliqui la pàgina, tot el material (fotos, vídeos curts, PDF, documents; fins a 30 fitxers de 50 MB) i enllaços. Pot ser per a totes les peces del disseny o per a una peça concreta.
- Hebra ho rep a **/cervell/pagines**: veu el text, baixa el material i munta la pàgina (títol, entradeta, portada, fins a 8 seccions amb foto i una galeria), fent servir directament les fotos de la marca. «Desa l'esborrany» o «Publica-la a les peces».
- La pàgina publicada surt a dalt de tot quan es toca l'etiqueta, amb els colors de la marca. La d'una peça concreta té prioritat sobre la del disseny.
- El material enviat és privat (només la marca i Hebra). Les fotos de la pàgina publicada són públiques.

## Exportació
- **Excel** (`/cervell/exporta.xlsx`, i cada marca la seva a Històric): portada amb xifres clau, comparativa, per mes, dissenys, canals, clients (codi anònim) i activitat. En català, amb filtres i formats.
- CSV en brut (`/cervell/exporta.csv`) amb separador «;» i accents correctes per a Excel.

## La pàgina segons el moment de la peça (v0.11)
- Si la marca ha marcat la peça com a venuda, la pàgina saluda i reordena els blocs segons quant fa que és de la clienta: **nova** (fins a 14 dies: regal, composició, àlbum, perfil), **a casa** (fins a 6 mesos: àlbum, quadern, votació) i **fa mesos** (reparació, quadern, àlbum). Els blocs amagats continuen amagats. Codi a `hebra/moments.py`.
- A les botigues, la fitxa NFC té l'enllaç «Ja és teva?» (`m=casa`): primer la cura i amb què combinar-la, sense botons de cabina. No es guarda res al mòbil; es compta un esdeveniment `moment` anònim.
