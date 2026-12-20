Licenza: PolyForm Noncommercial 1.0.0. Uso personale, di studio e non commerciale libero; per uso commerciale contattami.

# Quadro volo 3D

Genera un quadro topografico con la rotta di un volo (che segue la quota reale), pronto per la stampa multicolore.
Formato predefinito: **20×20 cm** (80% del formato originale), con cornice di 8 mm inclusa. Il formato **25×25 cm** resta selezionabile.

## Avvio (Windows)

1. Installa **Python 3.10 o superiore** da https://www.python.org/downloads/ (spunta *Add python.exe to PATH*).
2. Estrai lo zip (o clona la repo) in una cartella.
3. **Doppio clic su `avvia.bat`.**

Si apre una finestra nera e, dopo pochi secondi, il browser su http://localhost:8000.
Il primo avvio prepara l'ambiente Python e scarica le dipendenze (circa 1 minuto, serve internet); i successivi sono immediati.
**Lascia aperta la finestra nera** mentre usi il programma: chiudendola si ferma.
Se rilanci `avvia.bat` mentre il programma è già aperto, riapre solo la pagina nel browser.

Se Windows mostra *"Windows ha protetto il PC"* o un avviso di sicurezza per un file scaricato, scegli *Ulteriori informazioni → Esegui comunque* (o *Esegui*).

**Versione sviluppo** (interfaccia Next.js su http://localhost:3000, serve anche Node.js 18+): doppio clic su `avvia-sviluppo.bat`.

### Problemi comuni
| Messaggio | Causa e soluzione |
|---|---|
| `start-lite.ps1 cannot be loaded… is not digitally signed` | Hai lanciato `.\start-lite.ps1` da PowerShell: Windows blocca gli script scaricati da internet. Usa `avvia.bat`, oppure `powershell -ExecutionPolicy Bypass -File .\start-lite.ps1`. |
| `Python 3.10 o superiore non trovato` | Installa Python (vedi sopra), chiudi la finestra e rilancia `avvia.bat`. |
| `La porta 8000 è occupata` | Un altro programma usa la porta 8000: chiudilo o riavvia il PC. |
| Nella pagina: `Il backend non risponde` | La finestra nera è stata chiusa: rilancia `avvia.bat`. |
| `Dati di elevazione non disponibili` | Il programma scarica le quote del terreno da internet: controlla la connessione. |

## Uso
1. Su Flightradar24 apri il volo dalla cronologia dell'aeromobile e scarica il **CSV** (o il KML). Con Gold sono disponibili 365 giorni.
   Per voli più vecchi si può usare l'archivio adsb.lol (licenza ODbL), convertendo la traccia in CSV.
2. Trascina il file (CSV, KML o GPX) nella pagina, scegli il formato e premi **Genera il quadro**.
3. Scarica il **3MF** (un oggetto con 3 parti) oppure gli **STL separati**.

## Misure del modello (formato 20×20 cm, 80%)
| Voce | 20×20 cm (default) | 25×25 cm |
|---|---|---|
| Lato totale | 200 mm | 250 mm |
| Cornice (larghezza) | 8 mm | 10 mm |
| Fondo nero | 1,6 mm | 2 mm |
| Cornice (altezza fissa) | 12 mm | 15 mm |
| Rilievo massimo | 12,8 mm | 16 mm |
| Rotta: larghezza | 1,6 mm | 2 mm |
| Rotta: altezza massima sul mare | 36 mm | 45 mm |
| Distanza minima rotta-terreno | 0,64 mm | 0,8 mm |
| Altezza totale (volo di crociera) | circa 39 mm | circa 49 mm |

Rilievo e rotta sporgono sopra la cornice. Lo spessore minimo della terra resta 0,8 mm (minimo stampabile).

## Parti del modello
| Parte | Colore | Contenuto |
|---|---|---|
| `cornice_nera` | nero | fondo + cornice, alta 12 mm fissi (il resto sporge) |
| `terra_verde` | verde | terra emersa (sopra lo zero), può sporgere dalla cornice |
| `rotta_gialla` | giallo | cortina piena dal fondo fino alla quota di volo, sempre sopra il terreno |

Il mare è il fondo nero a vista. In slicer assegna un filamento a ciascuna parte (stato noto: Bambu Studio può non
riconoscere i colori del 3MF; in quel caso usa gli STL separati o assegna i filamenti a mano).

## Quota di volo
La rotta segue l'altitudine del volo: il CSV di Flightradar24 la riporta in piedi (colonna `Altitude`), KML e GPX in metri.
Rilievo e quota usano **la stessa scala verticale**: l'esagerazione automatica è la più alta che rispetta sia l'altezza del
rilievo sia il tetto della rotta. Se manca la quota, o si disattiva l'opzione, la rotta segue il rilievo.
La cortina da 1,6 mm è sottile e alta fino a 36 mm: maneggiala con cura e, se serve, aumenta la larghezza rotta a 2–2,4 mm.

## Rotta stampata a parte (tolleranza)
Nelle opzioni, "Tolleranza rotta incollata" (mm per lato): 0 = stampa unica; 0,1–0,2 = la terra viene scavata attorno al nastro
con questo gioco, così la rotta stampata a parte entra nella scanalatura. La scanalatura segue la griglia del terreno,
quindi il gioco reale è tra il valore impostato e circa 0,5 mm in più.

## Come funziona
CSV/KML/GPX → riquadro quadrato attorno alla rotta (Web Mercator) → quote Terrarium (AWS, gratuite, in cache in `backend/.cache`) →
griglia (0,64 mm a 20×20 cm, 0,8 mm a 25×25 cm) → solidi chiusi senza sovrapposizioni → 3MF + STL.

## Parametri
`backend/app/geometry.py`, classe `Params` (valori di riferimento a 250 mm) e `Params.scaled(s)` per un formato in scala `s`.

## Test senza rete
```powershell
cd backend
.\.venv\Scripts\python.exe -m app.selftest
```
Controlla solidi chiusi, lettura della quota (FR24, KML, GPX), scala unica di rilievo e rotta, cornice fissa, tolleranza e formato 80%.

## Dati e licenze
- Terreno: tile Terrarium da AWS Open Data / Mapzen (SRTM, NASADEM, GMTED, ETOPO1 e altre fonti): richiede attribuzione.
- Tracce di volo da adsb.lol: licenza ODbL, attribuzione richiesta. I CSV scaricati da Flightradar24 hanno condizioni d'uso personali.
