# Galleria Palau – Santo Stefano, sotto i fondali reali

Una galleria **immaginaria** tra la costa est di Palau e l'isola di Santo Stefano, disegnata in 3D con Blender sotto i fondali veri del canale. Da Santo Stefano un ponte ad arco porta a Punta Chiara, a La Maddalena.

È la variante di [Ponti Palau – Santo Stefano – La Maddalena](https://github.com/fabiovitiello/ponti-maddalena): qui il ponte di Palau è sostituito dalla galleria.

![Fondali](docs/fondali.png)

## Guardalo subito, senza programmi

- **[Apri il modello nel browser](https://fabiovitiello.github.io/galleria-maddalena/)**
- oppure **[scarica il file HTML](https://github.com/fabiovitiello/galleria-maddalena/releases/latest/download/galleria_maddalena.html)** (circa 21 MB) e aprilo con un doppio clic: funziona anche senza internet

Puoi togliere il mare, aprire lo spaccato, vedere la galleria in trasparenza, leggere il profilo quotato e percorrere tutto il tragitto in auto.

## La galleria

| | |
|---|---|
| Lunghezza tra gli imbocchi | circa 3.890 m |
| Tratto sotto il mare | circa 1.180 m |
| Fondale massimo sul tracciato | circa 38 m |
| Punto più basso della strada | circa 68 m sotto il mare |
| Roccia minima sopra la volta, sotto il mare | 20 m |
| Pendenza massima | 5% |
| Sezione | una canna da 11,2 m di diametro interno, 2 corsie |
| Sicurezza | galleria di servizio parallela, uscite ogni 250 m |

**Perché quasi 4 km per attraversarne 1,2?** Il fondale arriva a 38 m. Con 20 m di roccia sopra la volta la strada scende a 68 m, e al 5% servono circa 1.400 m di rampa per lato. A Palau la rampa fa una curva sotto la collina.

| Spaccato (altezze ×3) | Spaccato da vicino |
|---|---|
| ![](docs/spaccato.png) | ![](docs/spaccato_vicino.png) |
| **Dentro la galleria** | **Imbocco di Palau** |
| ![](docs/in_galleria.png) | ![](docs/imbocco_palau.png) |
| **Ponte di Punta Chiara** | **Panoramica** |
| ![](docs/ponte_punta_chiara.png) | ![](docs/panoramica.png) |

## Quanto sono reali i fondali

Le profondità vengono da EMODnet Bathymetry (DTM 2024), che sul tracciato usa un rilievo dell'Istituto Idrografico della Marina (riferimento `IIM_9098-2`). Il passo è di circa 87 × 116 m.

- Tra un punto e l'altro, e tra l'ultimo punto e la riva, il fondale è **interpolato**: scogli isolati e piccole secche non si vedono.
- Il colore del fondale indica la **profondità** (isobate ogni 5 m), non il tipo di fondo. Solo vicino a riva è la foto vera.
- La roccia sotto il fondale è **ipotizzata**: non ci sono dati di sondaggi.
- **Non usare per la navigazione.**

Terreno: Copernicus, passo 30 m. Altezze degli edifici stimate. Mare al largo a colore uniforme. Galleria, ponte, strade nuove, auto e barche sono inventati: è uno studio visivo, **non un progetto di ingegneria**.

## File

Nella pagina [Releases](../../releases/latest): `galleria_maddalena.html`, `galleria_maddalena.blend` (Blender 5.0, immagini incluse) e `galleria_maddalena.glb`.

## Rigenerare

```bash
pip install requests numpy scipy pillow tifffile imagecodecs shapely pyproj
python scripts/scarica.py                                  # dati aperti in data/
python scripts/prepara.py                                  # geometria e foto in output/
blender -b -P scripts/blender_scena.py -- glb              # modello per il web
python scripts/crea_html.py                                # docs/galleria_maddalena.html
blender -b -P scripts/blender_scena.py -- scena            # file .blend
blender -b -P scripts/blender_scena.py -- vista spaccato   # immagine
```

## Licenze e fonti

Codice: MIT. Il modello deriva da dati aperti, da citare se lo riusi:
- EMODnet Bathymetry Consortium, EMODnet Digital Bathymetry (DTM 2024)
- Ortofoto della fascia costiera 2022 © Regione Autonoma della Sardegna, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0), elaborata
- © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright)
- Copernicus DEM GLO-30: © DLR e.V. 2010-2014 e © Airbus Defence and Space GmbH 2014-2018, fornito nell'ambito di COPERNICUS dall'Unione Europea e dall'ESA; tutti i diritti riservati
- [three.js](https://threejs.org) r147, MIT
