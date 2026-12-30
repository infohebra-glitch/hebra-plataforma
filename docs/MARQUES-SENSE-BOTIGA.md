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
