# SkyScope Worker (Cloudflare)

Cloudflare Worker, joka ottaa vastaan Raspberry Pi:n exporterin snapshotit ja tarjoaa niistä julkisen API:n. Tiedot tallennetaan Cloudflare D1 -kantaan `skyscope`.

Tuotannossa: `https://skyscope-api.noeljeromaa.workers.dev`

## Yksityisyys

Lentokoneiden ADS-B-sijainnit ovat julkisia. Siksi mikä tahansa koneen etäisyys vastaanottimeen, myös pyöristetty, tai koneiden järjestys etäisyyden mukaan paljastaisi aseman paikan kolmiomittauksella. Siksi:

- Worker hyväksyy vain skeeman version 2, jossa ei ole etäisyyksiä.
- Jos lähettäjä silti lisää etäisyyskenttiä, niitä ei tallenneta eikä näytetä.
- Koneet tallennetaan ICAO-tunnuksen mukaisessa järjestyksessä, ei lähettäjän järjestyksessä.
- Migraatio `0005` tyhjentää D1:stä kaikki aiemmin tallennetut etäisyydet. Tarkka historia säilyy vain Pi:n omassa SQLite-kannassa.

Kuntotiedoissa ei ole sijaintia, isäntänimeä eikä IP-osoitetta.

## Rajapinta

| Reitti | Sisältö |
| --- | --- |
| `POST /api/ingest` | Pi:n snapshot. Vaatii `Authorization: Bearer <INGEST_TOKEN>`. |
| `GET /api/status` | Aseman tila (`online`/`stale`/`offline`), viimeisin mittausaika ja kuntotiedot. |
| `GET /api/live` | Juuri nyt kuultavat koneet. |
| `GET /api/passes` | Viimeisimmät ohitukset, tai `?date=YYYY-MM-DD` koko Helsingin päivän ohitukset sivutettuna. |
| `GET /api/stats` | Päivän konemäärä ja ohitusten määrä. |

### `/api/status`

```json
{
  "state": "online",
  "last_update": "2026-12-12T21:00:00.000Z",
  "received_at": "2026-12-12T21:00:00.412Z",
  "health": {
    "cpu_temp_c": 51.2,
    "under_voltage_now": false,
    "frequency_capped_now": false,
    "throttled_now": false,
    "soft_temperature_limit_now": false,
    "under_voltage_since_boot": false,
    "frequency_capped_since_boot": false,
    "throttled_since_boot": false,
    "soft_temperature_limit_since_boot": false,
    "load_1m": 0.42, "load_5m": 0.38, "load_15m": 0.3,
    "memory_used_percent": 25, "memory_available_mb": 2845,
    "disk_used_percent": 28.2, "disk_free_gb": 22.4,
    "uptime_seconds": 86400,
    "readsb_messages_total": 100000,
    "readsb_messages_per_minute": 1200,
    "collector_last_observation_at": "2026-12-12T20:59:50.000Z"
  }
}
```

- Tila lasketaan Pi:n mittausajasta (`captured_at`). Jos Pi:n kello on edellä, käytetään vastaanottoaikaa, joten vanha tieto ei voi näyttää tuoreelta. `online` = alle 90 s, `stale` = alle 5 min, muuten `offline`.
- Arvo `null` tarkoittaa, ettei Pi saanut lukemaa luettua. Arvoja ei arvata.
- `readsb_messages_per_minute` lasketaan kahden peräkkäisen snapshotin viestilaskurin erotuksesta. Se on `null` ensimmäisen lähetyksen jälkeen, yli 15 minuutin katkon jälkeen ja jos readsb on käynnistynyt uudelleen.
- Alijännite ja kuristus tulevat Raspberry Pi:n firmwaren `get_throttled`-biteistä. `*_since_boot` kertoo, onko näin käynyt edellisen käynnistyksen jälkeen.

## Päivitys tuotantoon

Ajetaan Macilla tämän hakemiston sisällä. Komennot eivät tulosta salaisuuksia.

```sh
cd backend/skyscope-worker
npx --yes wrangler@4.173.1 login
npx --yes wrangler@4.173.1 d1 migrations list skyscope --remote
npx --yes wrangler@4.173.1 d1 migrations apply skyscope --remote
npx --yes wrangler@4.173.1 deploy
```

`INGEST_TOKEN` on Workerin salaisuus. Sitä ei kirjoiteta `wrangler.toml`-tiedostoon eikä repoon. Uusi token asetetaan komennolla `npx --yes wrangler@4.173.1 secret put INGEST_TOKEN`, ja sama arvo kirjoitetaan Pi:n tiedostoon `/etc/skyscope/exporter.env`.

## Testit

```sh
cd backend/skyscope-worker
npm test
```
