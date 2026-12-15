# Plan consolidado — qué hacer en `ccarf-rpg`, por importancia y esfuerzo

Consolida y deduplica los cinco informes de `docs/20261206/` (minimax, deepseek, glm, mimo, bonsai).
Las cifras de producto vienen del panel `/stats` (`data.rpg`): **206 fichas, 202 en nivel 1, 4 caballeros,
0,01 guardianes vencidos de media, 5,45 guardados por jugador**.

Esfuerzo: **S** ≈ menos de 2 h · **M** ≈ media jornada a dos días · **L** ≈ una semana o más.

Estado de cada punto: **[verificado]** lo comprobé en el código al consolidar; **[informe]** lo afirman
los informes y encaja con el código pero no lo he ejecutado; **[dudoso]** el informe se equivoca o
exagera (detalle al final).

---

## P0 — Antes de invitar a nadie (bugs que rompen la partida delante del jugador)

| # | Qué | Esf. | Fuentes |
|---|---|---|---|
| 1 | **PvP: los bits de ronda están al revés.** El Worker manda `{host:ah, guest:ag}` (booleanos, `worker.js:1051`) y el cliente hace `d.host === miIdReino` (`game:4783`), que nunca es cierto: cada jugador ve los aciertos del rival como suyos. Renombrar en el Worker a `okHost/okGuest` y comparar contra `pvp.host`. **[verificado]** | S | mimo |
| 2 | **PvP: el timeout revienta el duelo.** `agotado()` hardcodea `D.i >= 3` (`game:4240`) mientras `responder()` usa `D.nPreg`; con criaturas de 1 pregunta el índice se sale y `preguntar()` lanza TypeError, dejando `G.inDuel` clavado. **[verificado que existe]** | S | mimo |
| 3 | **PvP: duelo forzado.** `acepta` no comprueba que el receptor tenga un reto pendiente de ese host: cualquiera arrastra a otro a un duelo. Registrar retos en el DO y exigir destinatario vigente. **[informe]** | S | mimo |
| 4 | **PvP sin salida.** Si el rival se desconecta o el DO hiberna, el cliente queda bloqueado (`G.inDuel`, `pvp.locked`) y Escape no actúa contra duelos; el Worker no expira duelos sin resolver. **[informe]** | S | mimo, glm |
| 5 | **Al cargar una partida de nivel 5 la vida máxima es la vieja.** `aplicarPartida` clampa `st.hp` contra `G.hpMax` y aplica `G.lvl` después (`game:2564-2566`). Calcular `hpMaxDe(st.lvl)` antes del clamp. **[verificado]** | S | mimo |
| 6 | **Morir y subir de nivel no guardan.** `morir()` no llama a `guardarPartida()`; subir de nivel tampoco. Son justo los dos momentos que el diseño dice que se guardan. **[verificado: no hay llamada dentro de `morir()`]** | S | mimo, deepseek, minimax |
| 7 | **XSS por el nombre de otro jugador.** El nombre lo elige el cliente (`?n=`), el Worker solo lo trunca a 18 caracteres y se pinta con `innerHTML` (`tools/pvp_patch.py:151`, `logLinea` → `s.innerHTML`). Escapar en el render y validar en el ingest (`[a-zA-Z0-9 áéíóúñ ]`). **[verificado que hay innerHTML con datos remotos]** | S | minimax, mimo |
| 8 | **409 tratado como éxito.** Si el reintento tras conflicto vuelve a dar 409, `r.rev != null` se toma por bueno: se limpia `sucio` y se adopta el `rev` ajeno sin haber escrito. **[informe]** | S | mimo |
| 9 | **Errores reales de D1 devueltos como 409** (`rev:0`) → el cliente reintenta en bucle. Distinguir conflicto de fallo de base/cuota. **[informe]** | S | mimo |
| 10 | **Los encuentros aleatorios nunca disparan.** `E.x/E.z` se reasignan a `me.pos` antes de medir el delta, así que `E.dist` siempre suma 0; solo funciona con `__dbg.enc.forzar()`. **[informe]** | S | mimo |
| 11 | **Spawn con aggro imposible:** aparece a 18-26 m con `aggro=true` y la regla de soltar está en ~15,7 m → suelta al frame siguiente. **[informe]** | S | mimo |
| 12 | **Al ganar te teletransporta:** `apartarDelCombate` corre también en `gana` (46-64 m o a la posada, sin aviso). **[informe]** | S | mimo |
| 13 | **`marcarVencidos` por nombre:** los nombres se repiten (10 mobs de ~4 especies por zona) y corre a 1200 ms fijos mientras las zonas cargan en lazy → mata homónimos y pierde zonas sin cargar. Marcar por id. **[informe]** | S | mimo |
| 14 | **Sin copia local del save.** El estado vive solo en memoria; si se cierra la pestaña sin red se pierde desde el último PUT bueno. Outbox en `localStorage` `{code, rev, payload, pendiente}` y subida al arrancar. **[verificado: solo se guarda `{code, rev, last}`]** | M | deepseek, minimax |
| 15 | **Cadencia de guardado contra la cuota de D1.** 60 s fijos = 1.440 escrituras/jugador/día contra 100.000/día compartidas con flashcards (~70 jugadores concurrentes lo rompen). Adaptativo (60 s en movimiento, 5 min parado) y escribir solo si el payload cambió (hash). **[verificado `CADA_GUARDADO = 60000`]** | M | minimax |
| 16 | **Sin captura global de errores.** No hay `window.onerror` ni `unhandledrejection` (el único `onerror` es el del WebSocket): una excepción = pantalla negra y cero señal. Handler → `POST` al Worker con `{msg, stack, build, zona}`, tope por sesión. **[verificado]** | S | deepseek, glm, minimax |
| 17 | **Worker sin rate limiting ni saneado de nombres** en `/p/<code>` ni en el WebSocket; mismo `404` para "no existe" y "sin permiso"; límite de mensajes/s y de tamaño en el WS. **[informe]** | S/M | deepseek, glm, mimo |
| 18 | **Identidad de presencia sin prueba:** el id deriva del código en `?c=` sin token y `activo()` da la voz al socket más nuevo → con el código de otro se suplanta su avatar. **[informe]** | M | mimo |
| 19 | **Credenciales en la URL:** el código viaja en la query del WS, y `STATS_KEY` en `?k=` (también en `/podar`, que es GET destructivo), comparada en tiempo no constante. Cabecera + comparación en tiempo constante. **[verificado en el Worker]** | S | mimo |
| 20 | **three.js desde `unpkg.com`** sin `integrity` ni copia local (`game:730-731`): una caída de unpkg deja el juego inservible. Vendorizar `three@0.169.0` + addons y servirlos desde el sitio. **[verificado: 2 referencias a unpkg]** | S | deepseek |
| 21 | **i18n roto en atributos y en el resultado del duelo.** `title="tu código de jugador"` (`game:562`) no está en `i18n.json` (sí la variante sin tilde) → en inglés sale "tu código of player"; igual el resultado del PvP. **[verificado]** | S | mimo, glm |
| 22 | **Sin `<noscript>` ni fallback sin WebGL**: negro absoluto. **[informe]** | S | deepseek |

---

## P1 — El embudo (esto es lo que mueve el número)

| # | Qué | Esf. | Fuentes |
|---|---|---|---|
| 23 | **Instrumentar hitos jugables**, no solo sync: `creado`, `pelea_iniciada`, `respuesta (ok/ko, dominio, ms)`, `muerte`, `duelo`, `sube_nivel`. Mismo patrón `blob2 LIKE 'rpg-%'` y hash truncado. Sin esto, todo lo demás de esta sección es adivinación. **[informe]** | M | los cinco |
| 24 | **Arreglar el primer minuto.** 202/206 en nivel 1: primera criatura a <20 s del spawn, vida que aguante dos fallos, texto explícito de qué se pierde al fallar, objetivo visible en el HUD hasta el primer vencido, primer duelo guiado. Medir con 23, no a ojo. **[informe + dato de panel]** | M | los cinco |
| 25 | **Ajustar combate con datos:** 25 de daño por fallo sobre 100 de vida y 60 s por pregunta castiga al principiante. Tunear daño/timer/EXP hasta "pierdes pero quieres la revancha". | M | glm |
| 26 | **Contadores por dominio en el save + migración.** `{dominio:{ok,ko}}` y `migrar(payload)` por versión (`v:1` ya existe pero no migra nada). Barato ahora, caro con historial. **[informe]** | S/M | glm, deepseek |
| 27 | **Panel de progreso in-game** (⚙ → Progreso): acierto % por dominio, guardianes, barras peor-primero como en flashcards. Una tarde en cuanto exista 26. | S | glm |
| 28 | **Repaso persistente de fallidas.** Hoy el registro guarda los últimos 12 combates en `localStorage` y se pierde al cambiar de navegador; es el mecanismo de retención que en flashcards sí existe. **[verificado el límite de 12]** | M | glm |
| 29 | **Validar en el servidor.** Hoy el resultado de cada ronda sale del flag `ok` que manda el cliente y las 301 preguntas con respuestas van embebidas (319 KB, 58 % del HTML): se gana todo desde devtools. Decidir si se acepta (es un juego de estudio) o se mueve la corrección al Worker. | L | mimo |
| 30 | **Móvil de verdad:** joystick + botones de acción. "Pensado para teclado" excluye a media audiencia potencial. Medir cuántos entran desde móvil y no juegan (23). | M | glm, deepseek, minimax |
| 31 | **Accesibilidad:** los dominios se distinguen solo por color (`DOM_COLOR`); forma o etiqueta por dominio y contraste del HUD en sabana/nieve. | M | minimax |
| 32 | **Peso de la ruta crítica:** `adv_knight.glb` pesa 3,5 MB y entra antes de poder jugar; 21-23 MB de modelos. Draco/meshopt (bajan a ~1/3), precargar solo la primera zona, `cache-control` largo en `models/*.glb`. **[verificado 3,6 MB]** | M | deepseek |
| 33 | **PWA / manifest** para la segunda visita; sin service worker complejo. | M | minimax, deepseek |
| 34 | **Fuente única de contenido:** el `POOL` está embebido en el HTML y las flashcards tienen `cards/cards.json`; dos copias del mismo temario divergen. | M | minimax, glm |
| 35 | **i18n con claves semánticas** (`duel.win`) en vez de texto español como clave, que rompe la traducción al reescribir una frase. Incremental, al tocar copy. | M | minimax, deepseek |
| 36 | **Reto diario** con semilla por fecha y racha: hoy nada hace que un jugador vuelva mañana. | M | minimax |
| 37 | **Descubrimiento de jugadores:** "N jugadores cerca" en el HUD, reto por nombre, matchmaking por nivel. | M | minimax |
| 38 | **Recuperar una partida perdida sin cuenta** (autoenvío del código o QR): hoy el código es la única credencial. | M | minimax |
| 39 | **Pipeline de ingestión de contenido** (fuente → validación → dedupe → build) para pasar de 347 a miles de preguntas. | M | minimax |

---

## P2 — Resistencia del build y de la publicación

| # | Qué | Esf. | Fuentes |
|---|---|---|---|
| 40 | **`ci.yml` separado de `publish.yml`.** Hoy cada push a `main` publica y el único chequeo es "existe el fichero y hay ≥20 modelos": un parche con error de sintaxis publica un juego muerto. CI = build + `node --check` del JS extraído + golden file del hash normalizado; publicar solo por tag o `workflow_dispatch`. **[verificado en `publish.yml`]** | M | los cinco |
| 41 | **Test de ancla única por módulo** y helper `once()` que falle con mensaje: hoy ~70 asserts y la mayoría solo comprueban presencia, no unicidad (los dos fallos reales —`lazy_world.py:28` prefijo, `inns_patch.py:207` `"""`— no los detecta ninguno). | M | mimo, deepseek |
| 42 | **Congelar la base:** `.bak` (4,8 MB) es la fuente real y se puede editar a mano; cualquier edición rompe los 40+ parches. `chmod -w` + check de hash en CI. | S | minimax, deepseek |
| 43 | **Rollback de una línea:** tag `build-<sha>` + release con el `site/` completo, porque `rsync --delete` borra la versión anterior. | S | minimax, deepseek |
| 44 | **Dejar de versionar lo generado** (HTML de 552 KB y `.bak`): el diff de cualquier cambio real es ruido. | S/M | deepseek, mimo |
| 45 | **Modularizar la salida** (`game.js` cacheable) para dejar de crecer a parches de texto. Versión incremental, no big-bang. | L | glm |
| 46 | **IaC y entornos** `preview`/`production` con bindings separados y deploy desde CI con tag (hoy `wrangler deploy` a mano). | S | minimax |
| 47 | **Lint/formato** (`ruff`, `black`) y `pre-commit` con el chequeo de fingerprint. | S | minimax |
| 48 | **Healthcheck** de Pages y del Worker cada 5 min, con aviso. | S | deepseek |
| 49 | **Runbook escrito:** rotar `STATS_KEY`, podar D1, publicar, revertir, restaurar `gh-pages`. | S | deepseek |
| 50 | **Podado de `partidas`:** el panel solo poda el espacio `s`; las partidas del RPG crecen sin TTL salvo `/podar?ns=p` manual. (Dejarlo fuera del panel fue deliberado: mirar cifras no debe borrar partidas.) | S | mimo |

---

## P3 — Pulido barato

| # | Qué | Esf. | Fuentes |
|---|---|---|---|
| 51 | **Ruta absoluta en `tools/make_map.py:19`** (`/Users/argami/.hermes/cache/scratch/mapa_cols.json`): en CI u otro portátil revienta. **[verificado]** | S | minimax |
| 52 | **`__pycache__` en `tools/`**: `PYTHONPYCACHEPREFIX` o pre-commit. | S | minimax |
| 53 | **Cache headers distintos** para `.glb` (inmutables, el hash va en el nombre), `game.html` (no-cache) y el redirect `juego.html`. | S | minimax, deepseek |
| 54 | **OG y favicon por idioma** en la portada bilingüe y en `game.html`; compartir el enlace hoy da preview desnudo. | S | minimax, glm |
| 55 | **README de gameplay**: qué es un dominio, cómo se sube de nivel, qué es un guardián; y sección "Diagnóstico" de por qué fallan los parches. | S | minimax, bonsai |
| 56 | **Pantalla de "primer minuto"** en el juego, combinando la ayuda `?` que ya existe. | S | minimax |
| 57 | **Traducir los ~190 `assert` en español** de `tools/*.py`: no los ve nadie, pero es lo que lee quien contribuye. | S | minimax, deepseek |
| 58 | **Botón "reportar pregunta"** en el repaso → fila en D1: la cola de calidad se construye sola. | S | glm |
| 59 | **Límite de `vencidos[]`** en el payload (hoy la lista completa, creciendo en cada guardado de 60 s). | S | deepseek |
| 60 | **Sello de build visible en el HUD** (hoy solo un comentario HTML) para diagnosticar "no veo el cambio". | S | glm |
| 61 | **Presets de calidad gráfica** (sombras, antialias, partículas) para móviles. | M | minimax |
| 62 | **Limpieza:** código muerto del mapa de puntos, `hero.jpg` comprimido. | S | glm |

---

## El orden que yo seguiría (tres tandas)

1. **Tanda de bugs (1 día):** 1, 5, 6, 2, 3, 4, 7 — el PvP y el guardado son lo que un jugador ve
   romperse, y son casi todos S. Después 10, 11, 12, 13, que son cuatro fallos de mundo que no se notan
   hasta que los buscas.
2. **Tanda de red de seguridad (1-2 días):** 16 (errores), 40 (CI ≠ CD), 41 (anclas), 42 (`.bak`), 43
   (rollback). A partir de aquí te atreves a tocar el juego con la web viva.
3. **Tanda de producto (1-2 semanas):** 23 (medir), luego 24 y 26+27 con lo que diga la medición.

Lo que **no** haría todavía: reescribir fuera del sistema de parches (45), auth con cuentas (el código ya
es identidad) y más mapa/criaturas (ninguna ataca que la primera partida enganche). Y el 29 (validar
respuestas en servidor) es una decisión de producto, no un bug: si el juego es de estudio, se acepta y
se documenta.

---

## Fiabilidad de cada informe

| Informe | Qué aporta de más | Cuánto fiarse |
|---|---|---|
| `mimo_fiindings.md` | Los bugs concretos con línea; es el más útil | Alto en lo que marca 🔴 (verifiqué 1, 2, 5, 6). Sus "otros hallazgos" son plausibles pero no los probó uno a uno. |
| `minimax_fiindings.md` | Priorización por riesgo y la cuota de D1 | Alto; coincide con el código en todo lo que comprobé. |
| `deepseek_fiindings.md` | Save local, three.js de unpkg, CI/CD | Alto; su tabla de evidencia cita fichero y línea. |
| `glm_fiindings.md` | Embudo, contadores por dominio, móvil | Alto en producto; avisa de que no recorrió el árbol entero. |
| `bonsai_findings.md` | Poco | **Bajo.** Afirma que no hay `.github/workflows` (existe `publish.yml`), que los nombres GLB son hashes por build (son los ids de especie de Quaternius, estables) y que hay "20 modelos" (son 32 publicados). Su punto válido es la validación de i18n, ya cubierto en 21. |

Coincidencias que suben la confianza: instrumentación del embudo (5/5), tests en CI (5/5), onboarding
(4/5), guardado local (3/5), XSS de nombres (2/5 + código).

---

# Revisión de arquitectura — qué es *low hanging fruit*

> Añadido tras consolidar los cinco informes. Se revisó el código (no los informes) para separar lo que
> **cuesta una tarde** de lo que es un proyecto. Todo lo de abajo se puede hacer sin reescribir el motor
> ni el Worker. Esfuerzo: **S** < 2 h · **M** media jornada.
>
> Criterio de "low hanging fruit": toca **una sola pieza**, tiene **verificación objetiva** (un comando
> que pasa/falla) y **elimina una clase de fallos**, no un síntoma.

## A. Arquitectura: mejoras baratas y de alto rendimiento

### A1 · `ci.yml` separado de `publish.yml`, con `node --check` y fingerprint
**Esf.: S (2 h). Impacto: alto. Sustituye a: #40, #41 (parte), #42 (parte).**

Hoy `publish.yml` se dispara con cada push a `main` y su único chequeo es "existe el fichero y hay ≥20
modelos": un parche con un error de sintaxis publica un juego muerto.

- `.github/workflows/ci.yml` (nuevo, en `pull_request` y en push a `main`): build → extraer el módulo JS del
  HTML y `node --check` → `probe.py --smoke` → fingerprint.
- `publish.yml`: `on: push: branches: [main]` → `workflow_dispatch` + tags `v*`.
- `tools/fingerprint.py` (nuevo): normaliza el HTML (quita comentarios, el sello de build y el espacio) y
  escribe `demo/build.sha256`. CI compara con el commiteado: si el HTML cambió sin que cambien los `.py`,
  alguien editó el artefacto a mano — que es exactamente el riesgo actual.

**Verificación:** `git checkout demo/ccarf-arena-demo.html` y tocar una línea → CI falla. Push a una rama →
`gh-pages` no cambia.

### A2 · Fuente única de configuración: zonas, dominios y exclusiones
**Esf.: M (3-4 h). Impacto: alto. No estaba en los informes: es el hallazgo de esta revisión.**

Los dominios del juego están escritos **en cuatro sitios**: `ZONES` en `tools/build_arena.py` (id, dominio,
bioma, colores), el array `ZONES` del HTML del juego, el mapa `ZONES` de `ccar-f/sync/worker.js` (ES/EN) y
`tools/i18n.json`. Lo mismo con la lista `EXCLUDE` del Worker (23 hashes escritos a mano en el código).

- `config/zones.json` (única fuente: id, dominio ES/EN, bioma, color) y `config/excluded.json`.
- `tools/build_arena.py` los lee; `tools/gen_worker_config.py` genera `ccar-f/sync/config.gen.js` (mismo
  patrón que ya usa `tools/i18n.json` → el HTML).
- Test que compara lo generado con lo commiteado.

**Por qué no es cosmético:** ya se vio la deriva en producción — tras un deploy, el panel sirvió ids de
zona (`5,4,3,1,2`) durante 15-30 s y luego los nombres; y una diferencia ES/EN en el Worker sale en el panel,
no en un error.

### A3 · Guardar solo si el estado cambió + outbox local
**Esf.: M (medio día). Impacto: el más alto de la lista. Sustituye a: #14, #15.**

Los dos fallos graves de datos están en el mismo sitio, `tools/save_patch.py`:

- **Se pierde progreso:** si la red cae, `guardarPartida()` captura el error y reintenta, pero el estado
  solo vive **en memoria**: cerrar la pestaña sin red pierde desde el último guardado bueno.
- **Se agota la cuota:** `CADA_GUARDADO = 60000` son 1.440 escrituras/jugador/día contra las 100.000
  filas/día de D1 **compartidas con las flashcards** (~70 jugadores concurrentes lo rompen).

Dos cambios en el mismo fichero:
1. **Hash del payload**: si el estado no ha cambiado, no se escribe (un jugador quieto pasa de 1.440 a
   ~60 escrituras/día).
2. **Outbox en `localStorage`**: al fallar el PUT, se guarda `{payload, ts}`; al volver la red o al arrancar,
   se sube. Con esto, perder una partida por red deja de ser posible.

**Verificación:** cortar la red, jugar 2 min, recargar → el estado vuelve. Contar filas nuevas en `partidas`
antes y después de 10 min de juego quieto.

### A4 · Endurecer el Worker: rate limit, comparación constante, `/podar` como POST
**Esf.: S (1,5 h). Impacto: alto. Sustituye a: #17, #19 (parte).**

- `STATS_KEY` se compara con `===`: usar `crypto.timingSafeEqual`.
- `/podar` es un **GET destructivo**: que sea POST + clave, y que la clave no viaje en la query.
- Límite de peticiones por IP en memoria (Map con TTL, unas 30 líneas): protege la cuota de D1/KV de un
  bucle accidental. Complementario a las reglas de rate limiting de Cloudflare, que no cuestan código.

### A5 · `/healthz` + aviso de caída
**Esf.: S (1 h). Impacto: medio. Sustituye a: #48.**

Un endpoint que responde el estado de D1, KV, el Durable Object y la versión del build, más un
`hermes-cron` cada 15 min que avise si falla. Hoy una caída del Worker se descubre porque alguien
escribe en el chat.

### A6 · Vendorizar three.js (sin CDN en tiempo de ejecución)
**Esf.: M (3 h). Impacto: medio-alto. Sustituye a: #20.**

El import map apunta a `unpkg.com` sin `integrity`: si unpkg se cae, el juego no arranca. Descargar
`three.module.js` y los addons usados a `site/vendor/three/` y apuntar ahí. Efecto colateral: con los
ficheros bajo tu control puedes poner `cache-control` largo.

### A7 · Migración del save versionada + `vencidos[]` acotado
**Esf.: S–M (2 h). Impacto: medio. Sustituye a: #8, #26, #59.**

`estadoActual()` ya emite `v: 1`; falta el sitio donde vivirán las migraciones. `migra(st)` con cadena
`v1→v2→…`, aplicado al restaurar, guardando el payload crudo en D1. Y `vencidos[]` hoy crece sin tope y
viaja en **cada** guardado: cap a 30.

### A8 · Un evento de instrumentación por partida (el 20 % de #23)
**Esf.: S (2 h). Impacto: alto de producto. Sustituye a: #23 (versión completa: L).**

No hace falta el esquema completo: **un** evento AE por sesión con `{creado, primera_criatura, primer_duelo,
primer_nivel, minutos}` y, si ya se puede, `{dominio, ok, ms}` por respuesta. Con eso el embudo
("202 de 206 en nivel 1") deja de medirse a ojo y el panel privado puede enseñar la curva.

### A9 · `probe.py --smoke` en CI
**Esf.: M (2 h). Impacto: alto. Complementa a #40.**

`tools/probe.py` ya levanta un servidor local, abre Chromium, crea personaje y evalúa JS dentro de la
página: es un banco de pruebas real. Le falta un modo `--smoke` (arrancar, crear personaje, comprobar que el
mundo existe y que el HUD pinta) y un paso de CI que lo corra: detecta "el build compila pero el juego no
arranca", que es justo lo que hoy no se ve.

### A10 · Dejar de versionar el HTML generado
**Esf.: S (30 min). Impacto: bajo pero inmediato. Complementa a #44.**

`demo/ccarf-arena-demo.html` (552 KB) es **generado** por `tools/build_arena.py` desde el `.bak`; el
repositorio lleva 32 MB de `.git` y el diff de cada build es ruido. Añadirlo a `.gitignore` (el `.bak` sí se
versiona: es la fuente real de los parches) y dejar que CI lo construya.

## B. Bugs verificados que también son *low hanging fruit*

Del consolidado, estos los he comprobado en el código y son de un rato:

| # | Qué | Dónde |
|---|---|---|
| 1 | PvP: los bits de ronda van en `host`/`guest` como **booleanos** y el cliente los compara con `miIdReino` → nunca es cierto, cada jugador ve los aciertos del rival como suyos | Worker `worker.js:1051` (`host: ah, guest: ag`) vs juego `game:4783` (`d.host === miIdReino`) |
| 2 | `agotado()` compara `D.i >= 3` mientras el duelo usa `D.nPreg` (puede ser 1) → el tiempo agotado no cierra el duelo | `game:4245` |
| 5 | Al cargar una partida de nivel 5, `aplicarPartida` clampa la vida contra `G.hpMax` **antes** de aplicar `G.lvl` → vida máxima vieja | `game:2564-2566` |
| 6 | `morir()` no llama a `guardarPartida()`; subir de nivel tampoco | `tools/save_patch.py` / `tools/death_patch.py` |
| 21 | i18n roto en atributos: `title="tu código de jugador"` no está en `i18n.json` → en inglés sale "tu código of player" | `game:562` |

## C. Correcciones a este mismo plan (verificadas al revisar el código)

- **#53 (cache headers) no es S en GitHub Pages.** `_headers` no existe ahí: las cabeceras solo se pueden
  poner moviendo el sitio a Cloudflare Pages o poniendo un Worker delante. Reclasificar: decisión de
  hosting, no tarea de una tarde. La parte*S* que sí vale: **A6** (vendorizar three.js) y **A2**.
- **#42 (congelar el `.bak`)**: el build **nunca** reescribe el `.bak` (`tools/build_arena.py:614` solo lo
  copia si no existe) y solo tiene 2 commits. El riesgo real es la edición manual → lo que hace falta es el
  **fingerprint de A1**, no un `chmod -w`.
- **#44 (dejar de versionar lo generado)**: lo generado por el build es `demo/ccarf-arena-demo.html`; el
  `.bak` es fuente, no se puede sacar de git (ver A10).
- **#20 (unpkg)**: confirmado, 2 referencias, sin `integrity` (ver A6).

## D. Lo que **no** es low hanging fruit (y por tanto no se toca ahora)

| Idea | Por qué no |
|---|---|
| Salir del sistema de parches (#45) | Reescribir 563 KB de HTML en módulos es un proyecto de semanas, no una tarde; A1+A2 dan la seguridad sin ese riesgo |
| i18n por claves (#35) | Refactorizar el diccionario en vivo rompe la traducción en producción; primero el guardián de deriva (A8) y luego, incremental |
| Auth con cuentas | El código de 10 caracteres ya es identidad y funciona; añadir cuentas es otro producto |
| Mover el sitio a Cloudflare Pages | Descripción de 1 tarde, sí, pero cambia DNS, caché y despliegue: decisión de infraestructura, no mejora de arquitectura barata. requiere su propio plan |
| Módulos ES en el Worker (partir `worker.js` en `src/`) | Cloudflare los empaqueta sin problema, pero es un refactor de 1.530 líneas con riesgo de deploy. **Se hace después de A2**, que ya parte la configuración en ficheros |
| Mover la corrección de respuestas al servidor (#29) | Es una decisión de producto (juego de estudio vs anti-trampas), no un arreglo |
