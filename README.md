# MatrixBox Belgrado

Vertrektijden van het openbaar vervoer in Belgrado (bus, tram en trolleybus van Beograd Plus) voor de MatrixBox met T-Skylt-firmware.

De tijden komen uit de **officiële dienstregeling** (GTFS, [data.gov.rs](https://data.gov.rs/sr/datasets/gradski-javni-prevoz-u-beogradu-gtfs/)). Ze zijn dus niet live: vertraging zie je niet.

## Hoe het werkt

```
data.gov.rs (GTFS-zip)
   │  GitHub Action, elke maandag: scripts/build.py
   ▼
GitHub Pages: stops.json, calendar.json, dep/<halte>.json
   │  opgehaald (en gecachet) door
   ▼
Cloudflare Worker (worker/index.js), spreekt dezelfde taal als data.t-skylt.se
   │  gewoon HTTP, poort 80
   ▼
MatrixBox: land "rs", vervoerder "bg"
```

Endpoints van de Worker:

| Pad | Wat |
|---|---|
| `/get_departures?station=20067` | volgende 15 vertrektijden; meerdere haltes met `20067-20068` |
| `/search_stop?station=slavija` | haltes zoeken (accenten maken niet uit) |
| `/get_deviations` | altijd leeg |

De MatrixBox zet zijn klok gelijk met de `Date`-header, maar Cloudflare maakt daar altijd GMT van. Daarom stuurt de Worker lokale tijd in Belgrado mee in `X-Local-Time` (`Sat, 10 Oct 2026 14:18:42 +0200`, het formaat van data.t-skylt.se). De aangepaste `fetch_data` op de MatrixBox geeft die header voorrang.

## Bronnen

| Vervoerder | Bron | Live |
|---|---|---|
| Belgrado (GSP) | [data.gov.rs](https://data.gov.rs/sr/datasets/gradski-javni-prevoz-u-beogradu-gtfs/) | nee |
| Renfe (Cercanías + AVE/LD) | [data.renfe.com](https://data.renfe.com) (CC BY 4.0), GTFS-RT van gtfsrt.renfe.com | ja (vertraging, uitval) |
| SNCF (TGV INOUI, OUIGO, Intercités, TER, ICE, Lyria) | [Réseau SNCF TGV, Intercités et TER](https://transport.data.gouv.fr/datasets/reseau-sncf-tgv-intercites-et-ter) (ODbL, © SNCF; de afgeleide data op Pages valt ook onder ODbL), GTFS-RT van proxy.transport.data.gouv.fr; station-ID = UIC-code, alle producten per station samen (`scripts/build_sncf.py`) | ja (vertraging per station, uitval) |
| Trenitalia, Italo | [trenitalia-gtfs](https://github.com/deryclem/trenitalia-gtfs), [italo-gtfs](https://github.com/deryclem/italo-gtfs) (CC BY 4.0, © Clément Desouche; officiële NeTEx van het Italiaanse NAP) | nee |
| Trenord | [dati.lombardia.it](https://www.dati.lombardia.it) | nee |
| EAV (Circumvesuviana e.a.) | [eavsrl.it/open-data](https://www.eavsrl.it/open-data/) | nee |
| ARST (treinlijnen Sardinië) | [arstspa.info](https://www.arstspa.info) | nee |
| LPP (stadsbussen Ljubljana) | [data.lpp.si](https://data.lpp.si) (open data; GTFS + live-API) | ja (live aankomsten) |
| CP (Portugal) | [publico.cp.pt](https://publico.cp.pt/gtfs/gtfs.zip) (licentie niet vermeld) | nee |
| Euskotren (Baskenland) | Moveuskadi, ftp.geo.euskadi.net (CC BY 4.0) | nee |
| Estland (Elron, bussen, Tallinn) | [landelijke GTFS](https://eu-gtfs.remix.com/estonia_unified_gtfs.zip) (Regionaal- ja Põllumajandusministeerium) | nee |
| Tsjechië (alle treinen) | [Oběhy/JrUtil](https://motis.obehy.cz/get-feeds/) omzetting van CIS JŘ (CC0) | nee |
| Letland: Vivi, Rīgas Satiksme, ATD | [data.gov.lv](https://data.gov.lv) (CC0) | nee |
| Hellenic Train (Griekenland) | [Transitous-GTFS](https://jbb.ghsq.de/gtfs/) (community, uit railway.gov.gr; geen licentie vermeld) | nee |
| Georgian Railway (Georgië, ook naar Jerevan en Bakoe) | [Transitous-GTFS](https://jbb.ghsq.de/gtfs/) (community, uit gr.com.ge en OpenStreetMap) | nee |
| State Railway of Thailand (Thailand) | landelijke GTFS "Namtang" van het Thaise ministerie van Verkeer (OTP, CC BY 4.0), via de [Mobility Database](https://mobilitydatabase.org/feeds/mdb-1831); alleen treinen, ritten met neptijden (00:00, 00:01, …) vallen weg | nee |
| Uzbekistan Railways (Oezbekistan) | vertrekstaten van de site van O'zbekiston Temir Yo'llari, met de hand overgezet naar `private/uz-bron/*.csv` (geen open data → privé in R2; `scripts/build_uz.py`, geen nachtelijke build) | nee |
| Tallinn stadsvervoer | transport.tallinn.ee (open; live vertrektijden) | ja |
| Oostenrijk compleet (ÖBB, WESTbahn, GYSEV, …) | [data.mobilitaetsverbuende.at](https://data.mobilitaetsverbuende.at) (account; eigen licentie → privé in R2; geheimen MVO_USER/MVO_PASSWORD) | nee |
| ÖBB (incl. Montafonerbahn, CAT) | [data.oebb.at](https://data.oebb.at/de/datensaetze~soll-fahrplan-gtfs~) (CC BY 4.0) | nee |
| HŽPP (Kroatië) | [hzpp.hr](https://www.hzpp.hr/GTFS_files.zip) | nee |
| SŽ + bussen (Nomago, Arriva, AP Murska Sobota, LPP) | landelijke GTFS van het [Sloveense NAP](https://www.nap.si) (account nodig; geheimen NAP_USER/NAP_PASSWORD) | nee (SIRI bevat alleen busposities, geen vertragingen) |

## Privé-data (Slovenië)

De NAP-data van Slovenië is alleen met een account beschikbaar en mag niet openbaar. De job `slovenia` in de
Action zet hem daarom niet op Pages maar in de privé-R2-opslag `matrixbox-private`, gebundeld in 128 bestanden
(`scripts/shard.py`); alleen de Worker kan erbij (binding `PRIVATE`). Geheimen: `NAP_USER`, `NAP_PASSWORD`,
`CLOUDFLARE_API_TOKEN` (R2 Edit). De NAP-download (~90 MB, traag) gebeurt één keer per week.

## Lokaal draaien

```bash
python3 scripts/build.py public          # downloadt de GTFS en maakt ./public
npx wrangler dev                         # Worker lokaal; zet DATA_URL in wrangler.toml
```

## Aanpassingen op de MatrixBox

In `departures/functions.py` stuurt `custom_apis` het land `rs` naar deze Worker in plaats van naar data.t-skylt.se. Verder staan Servië en het vlaggetje in `web.py` en `dicts.py`. Let op: een firmware-update van T-Skylt overschrijft deze bestanden. Opnieuw toepassen:

```bash
cd /Volumes/CIRCUITPY && patch -p1 < ~/Desktop/matrixbox-belgrado/matrixbox/departures.patch
```

(De MatrixBox heeft weinig vrije ruimte; als `patch` faalt omdat de schijf vol is, overschrijf de bestanden dan ter plekke.)

Georgische letters (voor de Georgische bestemmingen) staan in `/lib/font_small.py`, buiten de patch. Na een firmware-update opnieuw toevoegen aan een kopie van dat bestand en terugzetten:

```bash
python3 matrixbox/georgian_font.py font_small.py
```

Hetzelfde voor de Thaise bestemmingen: de letters staan in `matrixbox/thai_font.py`, voor `font_small` (lijstweergave) én `font_large` (scrollweergave). Het bord kent geen tekens boven of onder een letter, dus elke combinatie (zoals รุ of ดื่) is één eigen teken in de Private Use Area (U+E000 en verder); het bouwscript zet de namen daarin om en laat een naam Latijns als er een letter in staat die nog niet getekend is. Nieuwe combinaties alleen achteraan `CLUSTERS` toevoegen, zodat de codes op het bord gelijk blijven. Opnieuw toevoegen na een firmware-update:

```bash
python3 matrixbox/thai_font.py font_small.py
python3 matrixbox/thai_font.py font_large.py
```

`strlen` in `functions.py` telt tekens die het actieve font niet kent als `_` (net als bij het tekenen); vroeger gaf dat een KeyError en viel de app terug naar het hoofdmenu.

De VBZ-weergave (`departures/skins/vbz/renderer.py`, ook buiten de hoofdpatch) zette elk niet-Zwitsers station terug naar Zürich HB. `matrixbox/vbz-renderer.patch` laat elk land toe; opnieuw toepassen met `patch -p1 < matrixbox/vbz-renderer.patch` vanuit de root van het bord. Bronnen zonder eigen lijnkleur (zoals Zweden via T-Skylt) krijgen daarin een vaste kleur. Voor Zweden zijn dat de officiële kleuren: `_OPERATOR_COLORS` per treinvervoerder (die bij SJ-stations als lijnnaam binnenkomt; SJ wit met zwart zoals het logo) en `_SE_COLORS` per vervoerder, soort vervoer en lijn (SL-metro en -spoorlijnen, Västtrafik-trams, Skånetrafiken stads-/regionbus, verder de huiskleur). Wat daar niet in staat krijgt een kleur afgeleid van de naam. De soort vervoer komt uit `functions.py` (rij-element 7, in de hoofdpatch).

Het font van die weergave (`skins/vbz/vbz_font.json`) mist van huis uit Å Ä Ö å Ü X x j Q; `matrixbox/vbz_font.py` tekent ze erbij:

```bash
python3 matrixbox/vbz_font.py vbz_font.json
```
