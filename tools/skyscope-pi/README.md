# SkyScope Raspberry Pi -ohjelmat

Nämä tiedostot ajetaan SkyScopen Raspberry Pi:llä. Tähän julkiseen hakemistoon ei tallenneta salaisuuksia eikä vastaanottimen sijaintia.

| Tiedosto | Pi:llä | Tehtävä |
| --- | --- | --- |
| `collector.py` | `/home/noel/skyscope/collector.py` | Lukee `/run/readsb/aircraft.json`-tiedoston 10 sekunnin välein ja tallentaa havainnot SQLite-kantaan `/home/noel/skyscope/skyscope.db` (taulu `observations`). |
| `systemd/skyscope-collector.service` | `/etc/systemd/system/skyscope-collector.service` | Pitää keräimen käynnissä ja käynnistää sen bootissa. |
| `readsb/readsb.example` | `/etc/default/readsb` | readsb:n asetukset. Koordinaatit ovat paikkamerkkejä: oikeat arvot ovat vain Pi:llä. |

Tiedostot on kopioitu Pi:ltä 12.12.2026 sellaisinaan. `collector.py` ja `skyscope-collector.service` ovat tavu tavulta samat kuin Pi:llä.

## Keräimen toiminta

- Ohittaa koneet, joilta on alle 2 viestiä tai joista ei ole kuultu yli 10 sekuntiin (`seen > 10`).
- Tallentaa ICAO-tunnuksen, kutsutunnuksen, sijainnin, barometrisen korkeuden (`alt_baro`, tekstinä, koska readsb voi antaa arvon `ground`), maanopeuden, suunnan, signaalin voimakkuuden ja viestimäärän.
- `UNIQUE(captured_at, icao)` estää saman koneen tallentamisen kahdesti samasta snapshotista.
- Kanta luodaan tarvittaessa. Olemassa olevaan historiaan ei kosketa.

## Tarkista, että Pi:n versio vastaa repoa

Pi:llä:

```sh
sha256sum /home/noel/skyscope/collector.py /etc/systemd/system/skyscope-collector.service
```

Vertaa tulosta repon tiedostojen tarkisteisiin (`sha256sum tools/skyscope-pi/collector.py tools/skyscope-pi/systemd/skyscope-collector.service`).

Asennuspaikkoja ei muuteta tässä vaiheessa. Pi:n päivitysohjain yhtenäistää ne myöhemmin omana työvaiheenaan.
