# Groq key check

- Fecha UTC: `2026-12-04T13:01:36.711789+00:00`
- Modelo: `qwen/qwen3.8-27b`
- Secrets declarados: **43**
- Secrets con valor: **30**
- Claves distintas (fingerprint): **30**
- Responden 200: **25**
- Restringidas (`organization_restricted`): **5**
- Rate limited (429): **0**

- Ráfaga de prueba: **6** peticiones con `DEDUPLICITY1`
- Claves que comparten organización con `DEDUPLICITY1`: **1**

| Secret | Fingerprint | HTTP | Code | Req limit | Req remaining | Req reset | Tok limit | Tok remaining | Tok reset |
|---|---|---|---|---:|---:|---|---:|---:|---|
| `GROQ_API_KEY` | `` | empty |  |  |  |  |  |  |  |
| `GROQ_REWRITE_KEY` | `292d4299f9` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `GROQ_REWRITE_2` | `28836aa221` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `GROQ_REWRITE_3` | `74ed608059` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `groq_KEY` | `78558be1c5` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `GROQ_TRANSLATION_KEY` | `c84007defd` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `GROQ_POLISH_KEY` | `fb856813c3` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `GROQ_POLISH2` | `7ca1d59434` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `GROQ_EUSKERA2` | `3243cea5ae` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `GROQ_RESUMEN` | `765ca72d76` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `GROQ_VALORACION1` | `1161e7008d` | HTTP 400 | organization_restricted |  |  |  |  |  |  |
| `GROQ_VALORACION2` | `d17960fa96` | HTTP 400 | organization_restricted |  |  |  |  |  |  |
| `GROQ_TITULARES` | `32286f76b2` | HTTP 400 | organization_restricted |  |  |  |  |  |  |
| `GROQ_EXTRA1` | `2383e57a57` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `GROQ_EXTRA2` | `3b4e328398` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `GROQ_EXTRA3` | `39df60f715` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `GROQ_EXTRA4` | `cd23672083` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `GROQ_EXTRA5` | `a5909d9a70` | HTTP 400 | organization_restricted |  |  |  |  |  |  |
| `GROQ_EXTRA6` | `4797114ebc` | HTTP 400 | organization_restricted |  |  |  |  |  |  |
| `GROQ_EXTRA7` | `` | empty |  |  |  |  |  |  |  |
| `GROQ_EXTRA8` | `` | empty |  |  |  |  |  |  |  |
| `GROQ_EXTRA9` | `` | empty |  |  |  |  |  |  |  |
| `GROQ_EXTRA10` | `` | empty |  |  |  |  |  |  |  |
| `GROQ_EUSKERA` | `` | empty |  |  |  |  |  |  |  |
| `GROQ_POLISH` | `` | empty |  |  |  |  |  |  |  |
| `GROQ_FRANCAIS` | `` | empty |  |  |  |  |  |  |  |
| `GROQ_FRANCAIS2` | `` | empty |  |  |  |  |  |  |  |
| `GROQ_ENGLISH` | `` | empty |  |  |  |  |  |  |  |
| `TRADUCCION_EUSKARA` | `` | empty |  |  |  |  |  |  |  |
| `TRADUCCION_EUSKARA1` | `6420c0ee84` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `TRADUCCION_EUSKARA2` | `00e147e269` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `TRADUCCION_POLACO` | `` | empty |  |  |  |  |  |  |  |
| `TRADUCCION_POLACO1` | `e7c9708db2` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `TRADUCCION_POLACO2` | `ad619a39a3` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `TRADUCCION_FRANCAIS` | `620b5207ba` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `TRADUCCION_FRANCAIS2` | `7939dcdcb2` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `TRADUCCION_FRANCAIS3` | `ab8bda6651` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `TRADUCCION_FRANCAIS4` | `a846b3be67` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `TRADUCCION_ENGLISH` | `` | empty |  |  |  |  |  |  |  |
| `TRADUCCION_ENGLISH1` | `27468b257f` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `TRADUCCION_ENGLISH2` | `02e085f328` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `DEDUPLICITY1` | `d76b0cb581` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |
| `DEDUPLICITY2` | `ee61023354` | HTTP 200 |  | 1000 | 999 | 1m26.4s | 8000 | 7982 | 134ms |

## Prueba de organización

Medimos el contador `x-ratelimit-remaining-requests` antes y después de 6 peticiones seguidas con `DEDUPLICITY1`. Las claves de la misma organización comparten contador, así que bajan al menos 6 unidades.

| Secret | Antes | Después | Delta |
|---|---:|---:|---:|
| `GROQ_REWRITE_KEY` | 998 | 997 | 1 |
| `GROQ_REWRITE_2` | 998 | 997 | 1 |
| `GROQ_REWRITE_3` | 998 | 997 | 1 |
| `groq_KEY` | 998 | 997 | 1 |
| `GROQ_TRANSLATION_KEY` | 998 | 997 | 1 |
| `GROQ_POLISH_KEY` | 998 | 997 | 1 |
| `GROQ_POLISH2` | 998 | 997 | 1 |
| `GROQ_EUSKERA2` | 998 | 997 | 1 |
| `GROQ_RESUMEN` | 998 | 997 | 1 |
| `GROQ_EXTRA1` | 998 | 997 | 1 |
| `GROQ_EXTRA2` | 998 | 997 | 1 |
| `GROQ_EXTRA3` | 998 | 997 | 1 |
| `GROQ_EXTRA4` | 998 | 997 | 1 |
| `TRADUCCION_EUSKARA1` | 998 | 997 | 1 |
| `TRADUCCION_EUSKARA2` | 998 | 997 | 1 |
| `TRADUCCION_POLACO1` | 998 | 997 | 1 |
| `TRADUCCION_POLACO2` | 998 | 997 | 1 |
| `TRADUCCION_FRANCAIS` | 998 | 997 | 1 |
| `TRADUCCION_FRANCAIS2` | 998 | 997 | 1 |
| `TRADUCCION_FRANCAIS3` | 998 | 997 | 1 |
| `TRADUCCION_FRANCAIS4` | 998 | 997 | 1 |
| `TRADUCCION_ENGLISH1` | 998 | 997 | 1 |
| `TRADUCCION_ENGLISH2` | 998 | 997 | 1 |
| `DEDUPLICITY1` | 998 | 991 | 7 |
| `DEDUPLICITY2` | 998 | 997 | 1 |

### Cabeceras de la clave de referencia

- `CF-RAY`: `a64b002bffd6b332-PDX`
- `Cache-Control`: `private, max-age=0, no-store, no-cache, must-revalidate`
- `Connection`: `close`
- `Content-Length`: `569`
- `Content-Type`: `application/json`
- `Date`: `Fri, 04 Dec 2026 13:01:36 GMT`
- `Server`: `cloudflare`
- `Strict-Transport-Security`: `max-age=15552000`
- `alt-svc`: `h3=":443"; ma=86400`
- `cf-cache-status`: `DYNAMIC`
- `set-cookie`: `__cf_bm=6o6keVD3KI7snqVVDS2mXABx0uH6Y4qfMVMmvgsdAqo-1796389295.9914935-1.0.1.1-KoQUsefjieYn07nzQ3qGg2GItIlqs0q8o9o0Bq5p_GnvQlk6nwV_2WSQrlxCzs7HlLsh3Ok23CTXeyqH2QFrp_2uD8NwflzXrLbo.3y9fSnQCzXKm2ECVxenyIsYS26j; HttpOnly; SameSite=None; Partitioned; Secure; Path=/; Domain=groq.com; Expires=Fri, 04 Dec 2026 13:31:36 GMT`
- `vary`: `Origin`
- `x-groq-region`: `geg`
- `x-ratelimit-limit-requests`: `1000`
- `x-ratelimit-limit-tokens`: `8000`
- `x-ratelimit-remaining-requests`: `991`
- `x-ratelimit-remaining-tokens`: `7986`
- `x-ratelimit-reset-requests`: `12m57.599s`
- `x-ratelimit-reset-tokens`: `105ms`
- `x-request-id`: `req_01m90janw4ejjrqpym1aed5kbb`

> Si todas las claves muestran un delta de 1 a 2 (su propia petición), cada clave tiene su propia organización. Si varias comparten un delta grande, comparten organización y, por tanto, cuota diaria.
