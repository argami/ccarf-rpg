# Revisión de código — El Reino de las Cartas (CCAR-F RPG)

Fecha: 2026-12-06 · Modelo: mimo-v2.6-flash · Alcance: `ccarf-rpg` (monolito + tooling) y `ccar-f/sync/worker.js`.

Método: tres revisiones en paralelo (lógica del juego, servidor/Worker, tooling) y verificación manual de todos los bugs marcados 🔴 antes de reportarlos.

## Qué hay

| Parte | Estado |
|---|---|
| Juego | Un monolito: `demo/ccarf-arena-demo.html`, 5.124 líneas (547 CSS + 4.394 JS), 551 KB |
| Fuente editable | Semilla `demo/ccarf-arena-demo.html.bak` (896 líneas) + 43 scripts Python (~5.500 líneas) que lo parchean por marcadores de texto |
| Build | `tools/build_arena.py` + `tools/make_site.py` → gh-pages vía CI. Reproducible byte a byte salvo el sello de fecha (verificado: rebuild → 1 línea de diff) |
| Backend | Worker `ccarf-sync`: D1 + Durable Object de presencia/duelos + Analytics Engine, panel privado tras `STATS_KEY` |
| i18n | 221 claves es→en en `tools/i18n.json`, aplicadas con observer por `tools/language_patch.py` |

Lo sano: build sólido y rápido (<1 s), publicación por un único camino reproducible, código muy comentado, guardado remoto con CAS/409 y reintentos bien pensado, casi no hay deuda marcada (3 TODO en todo el repo).

## Bugs verificados (confirmados a mano en el código)

1. 🔴 **El host del PvP siempre ve mal los resultados.** El Worker manda en `ronda` `{host: ah, guest: ag}` con bits 0/1 (`sync/worker.js:1051`) y el cliente compara `d.host === miIdReino` (`demo/ccarf-arena-demo.html:4783`), que nunca es cierto: los pips registran siempre la respuesta del rival.
   Fix: derivar `mio` de `pvp.host === miIdReino` (guardado al recibir `duelo`) y mapear los bits por jugador.
2. 🔴 **Timeout que revienta el duelo.** `agotado()` hardcodea `D.i >= 3 || D.aciertos >= 2` (`:4240`) mientras `responder()` usa `D.nPreg/D.necesarias` (`:4204`). Con una criatura de 1 pregunta —las normales: `mob.qs` en `:1592`, sólo los jefes llegan a 3— el timeout hace `D.i++` fuera de rango y `preguntar()` revienta con TypeError sobre `c.d`, dejando `G.inDuel` clavado.
   Fix: usar `D.nPreg/D.necesarias` igual que en `responder()`.
3. 🔴 **Partidas de nivel 5 cargan con 100 de vida máxima.** `aplicarPartida` clampa `st.hp` contra el `G.hpMax` viejo y aplica `G.lvl` después, sin recalcular (`:2564-2566`).
   Fix: aplicar `hpMaxDe(st.lvl)` antes del clamp y regenerar `G.hp`.
4. 🔴 **Duelo forzado.** `acepta` (`sync/worker.js:1149`) no comprueba que el receptor tenga un reto pendiente de ese host: cualquiera arrastra a un jugador a un duelo que nunca pidió.
   Fix: registrar retos pendientes en el DO y exigir que `a.id` figure como destinatario vigente.
5. 🔴 **XSS en el registro.** `retoPend.nombre` (hasta 18 caracteres que controla el atacante vía `?n=`) se concatena en `logLinea()` (`:4761`), que inserta el HTML con `innerHTML` (`:4433`).
   Fix: escapar el nombre o montar la línea con `textContent`.
6. 🔴 **i18n roto.** `title="tu código de jugador"` (`:562`) no está en `tools/i18n.json` (la variante sin tilde sí) → en inglés queda *"tu código of player"*; igual el resultado del duelo PvP entero (`:4220-4239`), que se queda en español.
   Fix: añadir las claves acentuadas y las frases generadas por JS.

## Otros hallazgos graves (no verificados uno a uno)

- **El guardado prometido no existe:** `morir()` hace `return` antes de `guardarPartida()` y subir de nivel tampoco guarda → hasta 60 s de progreso perdidos con un crash o un reload.
- **Duelo sin salida:** si el rival se desconecta o el DO hiberna, el cliente queda con `G.inDuel` y `pvp.locked=true` sin poder moverse (Escape sólo actúa contra criaturas); el worker no expira duelos sin resolver.
- **El servidor no valida nada:** el resultado de cada ronda sale del flag `ok` que manda el propio cliente, y las 301 preguntas con sus respuestas van embebidas en la página (319 KB, el 58% del HTML) → se puede ganar todo con devtools.
- **409 en falso:** si el reintento tras un conflicto vuelve a dar 409, `r.rev != null` se trata como éxito: se limpia el flag sucio y se adopta el `rev` ajeno sin haber escrito el payload → cambios locales perdidos en silencio.
- **Encuentros aleatorios nunca disparan:** `E.x/E.z` se reasignan a `me.pos` antes de medir el delta (`:3674`), así que `E.dist` siempre suma 0; sólo funciona vía `__dbg.enc.forzar()`.
- **Spawn con aggro imposible:** `aparecerEncuentro` spawnea a 18-26 m con `aggro=true` pero la regla de soltar está en ≈15.7 m → el encuentro suelta el aggro al frame siguiente.
- **Teletransporte al ganar:** `apartarDelCombate` se ejecuta en todos los resultados, también `gana` → ganar te mueve 46-64 m o a la posada sin aviso.
- **PvP sin KO:** la vida del servidor parte de 100 y el daño real es un flat al final, así que `vida<=0` es inalcanzable en 5 rondas; la barra del rival miente.
- **marcarVencidos por nombre:** los nombres de mob se repiten (10 mobs de ~4 especies por zona) y corre a 1200 ms fijos mientras las zonas cargan en lazy → mata homónimos y pierde los de zonas sin cargar.
- **Worker sin límites:** `webSocketMessage` no limita tamaño ni tasa (ampliación O(n) vía `difundir`); el tope de 256 KB sólo existe en el PUT de HTTP.
- **Identidad sin prueba:** el id de presencia deriva del código enviado en `?c=` sin token, y `activo()` da la voz al socket más nuevo → con el código de otro jugador se silencia y se suplanta su avatar.
- **Credenciales en URL:** el código del jugador viaja en la query del WS y `STATS_KEY` en `?k=` de `/stats` y `/podar` (GET destructivo), comparado en tiempo no constante.
- **Errores de D1 como 409:** un fallo real (cuota agotada, base caída) se devuelve como `conflict` con `rev:0` → el cliente reintenta en bucle.
- **Podado incompleto:** `stats` sólo poda el espacio `s`; `partidas` del RPG crecen sin TTL salvo llamada manual a `/podar?ns=p`.
- **Rama KV sin CAS:** leer-comparar-escribir sin condición → dos dispositivos con el mismo `rev` pueden pisarse.
- **onclose incompleto:** limpia `remotos` pero no `retoPend` ni `pvp`; tras reconectar queda un reto colgado que el servidor ignora en silencio.

## Tooling

- **Cero tests, cero lint, ningún `.js` trackeado.** El CI sólo comprueba que existan `site/game.html`, `site/index.html`, `site/juego.html` y ≥20 `.glb`: un parche con error de sintaxis publica un juego muerto en gh-pages sin aviso.
- **Pipeline frágil:** 35 `apply()` encadenados a mano en orden fijo e indocumentado (`build_arena.py:570-600`); 6 parches (inns, chargen, save, castle, contact, aggro) sólo encuentran su marcador después de otro.
- **Asserts que no aseguran:** ~70 asserts, 60 sólo comprueban presencia (no unicidad), 6 sin mensaje, y todos desaparecen con `python -O`. El README promete "fails loudly if its anchor does not appear exactly once" y no es cierto.
- **Duplicación:** `swap()` reimplementada en 9 módulos con firmas distintas; `re.search(...).group(0)` sin comprobar `None` en `build_arena.py:110,117,170`.
- **HTML generado trackeado:** cualquier mano sobre `demo/ccarf-arena-demo.html` se pierde en el siguiente build y su diff de 563 KB tapa los cambios reales.
- **Semilla con fallback muerto:** la rama que crea el `.bak` si falta (`build_arena.py:614`) es inalcanzable, porque el `.bak` ya se abrió en `:106`.
- **i18n con huecos:** 221 claves cubren bien los nodos de texto estáticos, pero fallan en atributos (`title`, `placeholder`) y en cadenas generadas por JS: `title="salir del combate perdiendo un poco de experiencia"`, `title="ayuda y teclas"`, `placeholder="cómo te llamas"`, el nombre de reserva `Posada`, y todo el resultado del duelo PvP (`:4220-4239`, `:4620-4624`).
- **Sin cubrir:** la lógica de combate/EXP/guardado (`EXP_NIVEL=144`, `NIVEL_TOPE=5`, `herir()`, `guardarPartida()`, `aplicarPartida()`) y las 399 líneas de `save_patch.py` no tienen ninguna prueba.

## Qué es muy necesario (por orden)

1. **Arreglar el flujo de duelo/PvP** — bugs 1, 2, 4 y el bloqueo sin salida. Es la función social del juego y hoy tiene cuatro formas de romperse delante de un jugador.
2. **Guardar de verdad al morir y al subir de nivel**, y dejar de tratar los errores de D1 como conflictos. Es la que hace perder gente sin que se note.
3. **Red mínima de seguridad** sólo si se va a dar más difusión: validar respuestas en el servidor, cerrar el XSS, límites de tasa en el WS, `STATS_KEY` en header y token de presencia.
4. **Tests + `node --check` en el CI**: extraer el JS del HTML y pasarlo por `node --check` antes de publicar (una línea en `publish.yml`), y tests sobre combate/EXP/guardado y el contrato de marcadores de `save_patch.py`.
5. **Completar el i18n** (atributos `title`/`placeholder` y frases generadas por JS, sobre todo el resultado del duelo).
6. **Ordenar el pipeline**: helper único `once()` que exija unicidad y falle con mensaje, `swap()` en un `_patchlib.py`, lista declarativa de orden, y dejar de trackear el HTML generado.

Dato de producto que refuerza todo lo anterior: de 206 fichas guardadas en D1, 202 están en nivel 1 y los guardianes vencidos promedian 0,01 — la gente empieza y no avanza.
