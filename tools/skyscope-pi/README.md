# SkyScope Raspberry Pi -ohjelmat

Nämä tiedostot ajetaan SkyScopen Raspberry Pi:llä. Tähän julkiseen hakemistoon ei tallenneta salaisuuksia eikä vastaanottimen sijaintia.

| Tiedosto | Pi:llä | Tehtävä |
| --- | --- | --- |
| `collector.py` | `/home/noel/skyscope/collector.py` | Lukee `/run/readsb/aircraft.json`-tiedoston 10 sekunnin välein ja tallentaa havainnot SQLite-kantaan `/home/noel/skyscope/skyscope.db` (taulu `observations`). |
| `systemd/skyscope-collector.service` | `/etc/systemd/system/skyscope-collector.service` | Pitää keräimen käynnissä ja käynnistää sen bootissa. |
| `readsb/readsb.example` | `/etc/default/readsb` | readsb:n asetukset. Koordinaatit ovat paikkamerkkejä: oikeat arvot ovat vain Pi:llä. |
| `skyscope_health.py` | `/opt/skyscope/skyscope_health.py` | Valvonta: lähettää Healthchecks.io-pingit 5 minuutin välein. |
| `systemd/skyscope-health.service` + `.timer` | `/etc/systemd/system/` | Ajaa valvonnan 5 minuutin välein. |
| `systemd/health.env.example` | `/etc/skyscope/health.env` | Mallipohja Healthchecks-osoitteille. Oikeat osoitteet ovat vain Pi:llä (root, 600). |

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

## Hälytykset (Healthchecks.io → Telegram)

`skyscope_health.py` ajetaan 5 minuutin välein. Se lähettää kaksi pingiä:

| Tarkistus | Milloin pingi lähtee | Healthchecks-asetus | Hälytys |
| --- | --- | --- | --- |
| **SkyScope Pi elossa** | Aina | Period 5 min, Grace 5 min | Pi ei ole lähettänyt mitään 10 minuuttiin |
| **SkyScope vastaanotto** | Kun readsb:n viestilaskuri on kasvanut edellisestä ajosta, `aircraft.json` on alle 2 min vanha ja kannan uusin havainto on alle 30 min vanha | Period 5 min, Grace 55 min | Vastaanotto tai keräin on ollut pysähdyksissä noin tunnin |

Kun vastaanotossa on vikaa, skripti lähettää osoitteeseen `…/log` syyn (esim. `viestimäärä ei kasva`). Se näkyy Healthchecksin tapahtumalokissa mutta ei itse hälytä. Kanta avataan vain lukutilassa.

Healthchecks-osoitteet ovat salaisuuksia: kuka tahansa osoitteen tietävä voisi kuitata tarkistuksen. Ne kirjoitetaan vain Pi:n tiedostoon `/etc/skyscope/health.env` (omistaja root, oikeudet 600). systemd lukee tiedoston rootina ennen kuin ajaa skriptin käyttäjänä `noel`.

Testit (Macilla tai Pi:llä repon juuressa):

```sh
python3 -m unittest discover -s tools/skyscope-pi/tests
```
