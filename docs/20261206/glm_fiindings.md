# Revisión de arquitectura — CCAR-F RPG (de POC a producto)

**Fecha:** 2026-12-06
**Autor:** revisión senior dev / arquitecto — modo glm (glm-5.3-flash)
**Alcance:** `ccarf-rpg` (juego, pipeline de build, contenido, publicación) + Worker `ccarf-sync`
(guardado de partidas, presencia, panel privado de estadísticas).
**Método:** el estado de datos viene del panel `/stats` desplegado (JSON de `data.rpg` verificado en vivo
durante la sesión, incluido el despliegue y comprobación del bloque Reino); el estado del pipeline viene
observado en primera persona durante el trabajo del día (dos anclas rotas detectadas al ejecutar el build);
el modelo de datos del guardado y la presencia, de los módulos `save_patch.py` / Durable Object `Reino`.
No es una lectura estática exhaustiva del árbol — para eso están las revisiones hermanas
(`deepseek_fiindings.md`, `mimo_fiindings.md`, `minimax_fiindings.md'); este informe se superpone en el
diagnóstico y aporta el ángulo de datos vivos + fragilidad del pipeline.

---

## Resumen ejecutivo

El dato que ordena toda la lista: **206 fichas guardadas, 202 en nivel 1, media de 0,01 guardianes
vencidos y 5,45 guardados por jugador**. La gente crea la ficha, guarda un par de veces y no juega. Eso
es embudo de primera experiencia, y hoy no hay telemetría que lo explique: los únicos eventos de
Analytics Engine son pull/push de sincronización. Toda mejora de producto es a ciegas sin instrumentar
primero.

La segunda constatación es de ingeniería: el juego se publica mediante parches de texto con anclas sobre
un HTML de 5.124 líneas, y en la sola sesión de hoy fallaron dos anclas sin que ningún check las
detectara — la red de seguridad actual es ojo humano + panel vivo.

Diagnóstico corto: **el producto no mide (ni retiene), y el build no protege lo que hay.**

---

## P0 — Inmediato (esto define si es producto o demo)

### 1. Embudo de primera experiencia
- **Problema:** con 202/206 jugadores en nivel 1 y 0,01 guardianes vencidos, la gente entra, guarda una
  vez y no vuelve a pelear. El juego asume que ya sabes jugarlo: sin guía explícita del primer minuto
  (qué criatura buscar, que `E` habla, qué se gana al acertar y qué se pierde al fallar).
- **Cómo:** guion del primer minuto para entrantes sin progreso: flecha/objetivo al primer monstruo de
  la pradera, aviso persistente de interacción hasta el primer vencido, y retro explicita del resultado
  de la primera pelea.
- **Esfuerzo:** M (diseño, no fontanería)

### 2. Telemetría de hitos
- **Problema:** los eventos AE (`rpg-pull`, escrituras) no registran nada jugable; saben cuántos crean
  ficha, no qué les pasa dentro. Sin esto el punto 1 es adivinación.
- **Cómo:** hitos como datapoints AE (mismo patrón `blob2 LIKE 'rpg-%'`, hash truncado de código, nunca
  el código en claro): `pelea_iniciada`, `pregunta_respondida (ok/ko + dominio)`, `muerte`, `duelo`,
  `sube_nivel`. Barato en AE y desbloquea estadística por dominio que hoy no existe en ningún sitio.
- **Esfuerzo:** S/M

### 3. Smoke test E2E en CI
- **Problema:** el pipeline de parches de texto con anclas es la mayor deuda técnica; en la pasada de
  hoy fallaron dos anclas (`lazy_world.py:28`, ancla de prefijo; `inns_patch.py:207`, ancla ausente) y
  una pérdida de funciones en silencio, sin que ningún check reaccionase. Un push que rompe el juego
  llega a producción.
- **Cómo:** correr `tools/probe.py` headless en el workflow: cargar, entrar, pelear, responder, guardar
  y restaurar con código; plus un test de ancla única por módulo de parche. Un build roto debe fallar el
  job, no descubrirse días después.
- **Esfuerzo:** M

### 4. Ajuste de combate
- **Problema:** 25 de daño por fallo sobre 100 de vida y 60 s por pregunta castiga al principiante; el
  0,01 de guardianes vencidos puede ser dificultad, no solo abandono.
- **Cómo:** con la telemetría del punto 2, tunear daño/timer/exp hasta "pierdes pero quieres la
  revancha". Medir, no tocar a ojo.
- **Esfuerzo:** M

### 5. Contadores de respuesta en el save (con migración)
- **Problema:** el payload (`estadoActual()`) lleva `{v,ts,nombre,personaje,altura,zona,pos,rumbo,hp,
  exp,lvl,coins,vencidos}` pero nada de precisión por dominio; y no hay función de migración para el
  `v:1` aunque el campo ya existe.
- **Cómo:** añadir `{dominio: {ok, ko}}` con migración (campo ausente = ceros) y `migrar(payload)` por
  versión. Es la base del repaso, del panel de progreso y de la estadística; barato ahora, caro con
  historial ya migrado.
- **Esfuerzo:** S/M

---

## P1 — Medio (calidad de producto)

### 6. Repaso persistente de fallos
- **Problema:** el registro de combates guarda solo los últimos 12 en `localStorage` (clave aparte, vía
  `tools/action_bar_patch.py`): se pierde al cambiar de navegador y no acumula — justo las preguntas que
  un jugador querría repasar.
- **Cómo:** guardar las preguntas falladas (id + dominio) en el payload y un modo "repaso" en la sesión;
  es el mecanismo de retención que en flashcards sí existe (Fallidas) y aquí falta.
- **Esfuerzo:** M

### 7. Panel de progreso in-game
- **Problema:** el jugador no ve su progreso más allá del HUD (nivel/hp/monedas); el aterrizaje del
  ⚙ → Progreso (acierto % por dominio, barras, guardianes) quedó en standby.
- **Cómo:** con los contadores del punto 5, es una tarde: acierto %, guardianes, barras por dominio,
  ordenadas peor-primero como en flashcards.
- **Esfuerzo:** S (una vez existe el punto 5)

### 8. Móvil de verdad
- **Problema:** "funciona en móvil pero pensado para teclado" excluye a media mitad del tráfico
  potencial; los manejadores táctiles son mínimos.
- **Cómo:** joystick virtual + botones de acción aunque sea mínimo; decidir el esfuerzo con la
  telemetría (¿cuántos entran desde móvil y no juegan?).
- **Esfuerzo:** M

### 9. Modularizar el output
- **Problema:** 548 KB de HTML creciendo por parches de string no escala ni en mantenimiento ni en
  caché; cada feature encarece todos los anclas.
- **Cómo:** extraer el JS del juego a `game.js` cacheable y versionado (el HTML queda de shell); el
  pipeline pasa a inyectar módulos en vez de reescribir texto. Versión incremental de la reforma, no
  big-bang. (Punto 9 de deepseek congela el `.bak`: mismo problema atacado desde otro extremo — son
  compatibles y se suman.)
- **Esfuerzo:** M (la reforma que conviene antes de crecer más)

### 10. Observabilidad
- **Problema:** un `TypeError` en producción solo lo ve el jugador que lo sufre; no hay reporte de
  errores ni contador en el panel.
- **Cómo:** reporte opt-in de errores JS al Worker (con sello de build, tope por sesión) + contador de
  errores en el panel privado.
- **Esfuerzo:** S/M

### 11. Límites anti-abuso en `/reino`
- **Problema:** el Durable Object acepta sockets y mensajes con validación mínima; una sala única
  ("mundo") sin rate limit es superficie abierta a abuso y a ruido para los conectados de verdad.
- **Cómo:** rate limit por conexión (mensajes/segundo) y cap de tamaño por mensaje además del ya
  existente de payload (256 KiB) en `partidas`.
- **Esfuerzo:** S

---

## P2 — Pequeño (pulido, una tarde cada uno)

12. **`_headers` en Pages y cabeceras de seguridad** en Worker y web (CSP básica, `X-Content-Type-Options`).
13. **Sello de build visible en el HUD** (hoy vive en un comentario HTML): imprescindible para
    diagnosticar "no veo el cambio".
14. **OG/meta/imagen para `game.html`**: compartir el enlace hoy da preview desnudo en WhatsApp/Slack.
15. **Botón "reportar pregunta" en el repaso** → fila en D1: la cola de calidad de contenido se
    construye sola.
16. **Limpieza:** código muerto del mapa de puntos, asserts de diagnóstico en español en `tools/*.py`,
    `hero.jpg` comprimido.

---

## Lo que NO haría todavía

- Reescribir de golpe fuera del sistema de parches (el P1-9 es la versión incremental).
- Auth real con cuentas: el código de 10 caracteres ya es identidad; duplicar credenciales complica el
  flujo actual sin atacar el problema de retención.
- Presencia multi-sala, más criaturas o más mapa: ninguna ataca que la primera partida enganche o no.

---

## Evidencia usada

| Afirmación | Fuente |
|---|---|
| 206 fichas, 202 en nivel 1, 4 caballeros, 0,01 guardianes vencidos de media, 5,45 guardados/jugador | bloque `rpg` del panel `/stats` — JSON verificado en vivo tras desplegar la versión `889f4dd4` |
| Países ES 277, MX 2, CO 2; pico de 274 altas el 2026-11-26 (prueba de carga, no tráfico real) | panel `/stats`: altas por día y países (AE) |
| Dos anclas rotas en una sola pasada de parches, sin check que las atrape | build del 2026-12-01: `tools/lazy_world.py:28` (ancla de prefijo) y `tools/inns_patch.py:207` (ancla ausente) |
| Payload del save sin contadores por dominio | `estadoActual()` en `tools/save_patch.py` (solo hp/exp/lvl/coins/vencidos) |
| Registro de combates limitado a 12, en localStorage separado | `revSlim`/`guardarLog` vía `tools/action_bar_patch.py` |
| HTML monolito de 5.124 líneas / 548 KB generado por parches de anclas | `demo/ccarf-arena-demo.html` tras `tools/build_arena.py` |
| Sala de presencia única (`idFromName("mundo")`) relé de posiciones, sin límites de mensajes | Durable Object `Reino` en `sync/worker.js` — leído durante el trabajo del panel |
| D1 TTL 180 días podado solo en el espacio `s:` (partidas no se podan al abrir el panel) | decisión tomada e implementada en `/stats` durante esta sesión |
