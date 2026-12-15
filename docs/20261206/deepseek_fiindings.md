# Revisión de arquitectura — CCAR-F RPG (de POC a producto)

**Fecha:** 2026-12-06
**Autor:** revisión senior dev / arquitecto — modo deepseek
**Alcance:** `ccarf-rpg` (motor, pipeline de build, contenido, publicación, CI) + Worker `ccarf-sync`
(guardado de partidas, presencia, panel privado de estadísticas).
**Método:** lectura del árbol, del pipeline (`tools/*.py`, 41 módulos, 8.371 líneas), del guardado
(`tools/save_patch.py`), del CI (`.github/workflows/publish.yml`), del Worker (`sync/worker.js`,
1.530 líneas) y del panel `/stats` en producción. No se ejecutó el juego extremo a extremo; el estado de
datos viene del panel desplegado, no de una simulación.

---

## Resumen ejecutivo

El motor está más terminado de lo que sugiere su forma: carga perezosa por zona, guardado con control de
revisiones (`rev` + 409 + reenganche), presencia por Durable Object, analítica en AE con códigos
hasheados, publicación automatizada y un panel privado real. No hace falta reescribirlo.

El diagnóstico es otro: **el producto no está protegido ni se mide**. Cuatro huecos concretos:

1. Nadie sabe si el juego se rompe. No existe un solo `window.onerror` ni `unhandledrejection` en las
   5.124 líneas del HTML: un error de un jugador es invisible.
2. El progreso vive solo en la red. `guardarPartida()` calcula el payload al vuelo y, si el PUT falla, el
   `catch` está vacío (`save_patch.py:172`). No hay copia local del estado: cerrar la pestaña sin red
   pierde desde el último guardado bueno, y reabrir sin red no recupera nada.
3. El CI no prueba el juego. `publish.yml` comprueba que los ficheros existen y que hay ≥20 modelos; nada
   más. Cada push a `main` publica por `rsync --delete`, sin tag ni vuelta atrás.
4. La dependencia externa no está fijada: three.js entra desde `unpkg.com` (`demo/ccarf-arena-demo.html:730`)
   sin `integrity` ni copia local.

Y el dato de producto que ordena toda la lista: de **206 fichas guardadas, 202 están en nivel 1** y la
media de guardianes vencidos es **0,01** (4 caballeros en todo el juego). La gente entra y no arranca.
Eso es onboarding y progresión, no infraestructura.

**Orden de ataque sugerido:** P0-4 (embudo) informa a P0-5 (onboarding); P0-1 y P0-2 evitan perder lo que
ya hay; P0-3 y P0-6 son deuda que se cobra sola si no se paga ahora.

---

## P0 — Inmediato (sin esto no es "funcional")

### 1. Guardado local primero, red después
- **Problema:** no hay copia local del estado. `estadoActual()` (`save_patch.py:129`) se serializa solo en
  el momento de subir; `escribirSync()` guarda únicamente `{code, rev, last}`. El `catch` de
  `guardarPartida()` (`save_patch.py:172-174`) traga el error: "offline: retried on the next cycle". Si la
  pestaña se cierra, se recarga o el móvil suspende, lo jugado desde el último PUT bueno se pierde, y sin
  red el jugador puede siquiera volver a su personaje.
- **Cómo:** escribir el payload en `localStorage` en cada guardado, antes del PUT (outbox de una posición):
  `{code, rev, payload, pendiente:true}`. Al arrancar, si hay `pendiente`, subir antes de pintar el reino.
  El servidor ya resuelve conflictos con 409 + reenganche, así que el reintento es seguro.
- **Esfuerzo:** S/M

### 2. Capturar errores del navegador y atarlos al build
- **Problema:** 0 ocurrencias de `onerror` / `unhandledrejection`. Un GLB que no carga, un contexto WebGL
  perdido o una excepción en el bucle de render producen pantalla negra y cero señales.
- **Cómo:** `window.onerror` + `unhandledrejection` → `POST /e` al Worker con
  `{msg, stack, url, build, zona, dev}`. El HTML ya lleva el sello `<!-- build AAAA-MM-DD HH:MM UTC -->`, así
  que el error queda atribuido a versión. Tope de 20 eventos por sesión para no inundar.
- **Esfuerzo:** S

### 3. Fijar y servir three.js desde el propio sitio
- **Problema:** `demo/ccarf-arena-demo.html:730-731` mapea `three` y `three/addons/` a `unpkg.com`, versión
  fijada pero sin `integrity`, sin caché propia y dependiente de un tercero. Un cambio o una caída de
  unpkg deja el juego inservible sin tocar el repo.
- **Cómo:** vendorizar `three@0.169.0` + los addons usados en `site/vendor/`, `importmap` apuntando a
  rutas locales, y `make_site.py` copiándolos. Es media tarde y elimina una clase entera de caídas.
- **Esfuerzo:** S

### 4. Instrumentar el embudo (y mirarlo)
- **Problema:** sabes cuántos entran, no qué les pasa dentro. Los 202/206 en nivel 1 son la consecuencia
  visible de esa ceguera.
- **Cómo:** cuatro eventos al Worker (`blob2` como `rpg-…`, mismo patrón que ya usas): `creado`,
  `primer_vencido`, `primer_duelo`, `sube_nivel`. Panel: embudo con caída por paso y mediana de tiempo
  hasta el primer vencido. Sin nombres ni códigos en claro (hash truncado, como ya haces).
- **Esfuerzo:** S/M

### 5. Arreglar el primer minuto de juego
- **Problema:** nadie vence guardianes. Con 0,01 de media, el primer combate está demasiado lejos, es
  demasiado caro o no se entiende qué se gana.
- **Cómo:** primera criatura a <20 s del punto de entrada de la pradera; vida tal que aguante dos fallos;
  texto explícito de qué se pierde al fallar; y una pista de objetivo visible en el HUD hasta el primer
  vencido. Medir con P0-4, no a ojo.
- **Esfuerzo:** M (diseño, no fontanería)

### 6. Rate limiting y respuestas opacas en el Worker
- **Problema:** el código de 10 caracteres es la única credencial y no hay límite de intentos por IP en
  `GET/PUT /p/<code>` ni en el WebSocket del reino. Permite enumeración a ritmo de red y abuso de escritura
  contra la cuota de D1 (100.000 filas/día, compartida con las partidas de verdad).
- **Cómo:** contador por IP con ventana de 60 s en el Durable Object (o KV con TTL corto), `429` al pasar;
  y mismo `404` para "no existe" y "sin permiso" para no dar oráculo. El límite de tamaño (256 KiB) ya está.
- **Esfuerzo:** S

---

## P1 — Medio (el siguiente escalón)

### 7. Pruebas reales en CI, separadas de la publicación
- **Problema:** el único chequeo del build es `test -s` + `n=$(ls site/models/*.glb | wc -l)`. El smoke bueno
  (`tools/probe.py`) necesita navegador y Worker vivo, así que no puede ir en cada commit. Y publicar y
  probar son el mismo job: un cambio que compila pero rompe el juego sale a producción.
- **Cómo:** `ci.yml` con (a) golden file: hash normalizado del HTML generado (tu `jsnorm` ya lo demuestra,
  "identical after stripping comments"), (b) un test por módulo de parche: el ancla debe aparecer
  **exactamente una vez** (el fallo de `tools/lazy_world.py:28`, ancla de prefijo, y el `"""` de
  `tools/inns_patch.py:207` no los detecta ningún `assert` actual), (c) Playwright headless sobre el build
  local: carga, entra al reino, comprueba HUD/minimapa y consola sin errores. `publish.yml` pasa a
  `workflow_dispatch` o tag.
- **Esfuerzo:** M

### 8. Rollback de una línea
- **Problema:** `rsync -a --delete site/ published/` sobre `gh-pages`. La versión anterior desaparece; si
  una build mala pasa los checks, no hay vuelta atrás.
- **Cómo:** tag `build-<sha>` + release con el `site/` completo, y `tools/rollback.sh <sha>`. El sello de
  build ya identifica qué está sirviendo.
- **Esfuerzo:** S

### 9. Congelar la base del pipeline
- **Problema:** `demo/ccarf-arena-demo.html.bak` (4,6 MB) es la fuente real y sigue siendo editable a mano;
  cualquier edición manual rompe los 41 parches que hacen `assert` sobre anclas de texto.
- **Cómo:** `.bak` inmutable (check de hash contra el último commit en CI) y regla: todo cambio nuevo entra
  como módulo con su ancla y su test. A medio plazo, extraer a módulos JS + bundler y matar el `.bak`.
- **Esfuerzo:** M

### 10. Sacar el peso de la ruta crítica
- **Problema:** `adv_knight.glb` pesa **3,5 MB** y es el modelo del personaje: entra antes de poder jugar.
  En total 21-23 MB de modelos; `.git` 32 MB y `site/` 58 MB.
- **Cómo:** comprimir los GLB con Draco/meshopt (suelen bajar a un tercio) empezando por los cuatro
  `adv_*.glb`; precargar solo la zona inicial; y `cache-control` largo en `models/*.glb` (verificar qué
  manda Pages). Medir TTI antes y después; hoy es el mayor coste percibido en móvil y en 4G.
- **Esfuerzo:** M

### 11. Dejar de versionar lo generado
- **Problema:** `demo/ccarf-arena-demo.html` (552 KB) y su `.bak` están en git, así que el diff de cualquier
  cambio real es ruido y el repo arrastra binarios.
- **Cómo:** ignorar el HTML generado y los `demo/models/*.glb`; generarlos en CI. Los binarios grandes, a un
  release. Con P0-2 el build deja de ser el sitio donde vive la verdad.
- **Esfuerzo:** S/M

### 12. Versionado explícito del guardado con migraciones
- **Problema:** el payload lleva `v:1` pero no hay función de migración ni tests; el panel ya depende de
  `zona`, `lvl`, `vencidos` y `coins` presentes o ausentes.
- **Cómo:** `migrar(payload)` con un `case` por versión y sus tests, antes de añadir los contadores que
  hacen falta para las estadísticas por dominio (aciertos/fallos, tiempo por pregunta).
- **Esfuerzo:** S/M

### 13. Accesibilidad y controles
- **Problema:** teclado sí, táctil apenas (4 manejadores), sin foco visible documentado ni contraste
  garantizado del HUD sobre biomas claros (sabana, nieve).
- **Cómo:** foco visible en diálogos, contraste del HUD comprobado en los cinco biomas, y un modo de juego
  con ratón aceptable. Es lo que decide si alguien que abre el enlace en un portátil sigue jugando.
- **Esfuerzo:** M

### 14. Claves i18n semánticas
- **Problema:** `DICC` e `i18n.json` usan el texto español como clave, así que reescribir una frase rompe su
  traducción en silencio.
- **Cómo:** migrar a claves (`hud.attack`, `duel.win`) al tocar copy, no en una campaña aparte.
- **Esfuerzo:** M (incremental)

---

## P2 — Pequeño (una tarde cada uno)

15. **`<noscript>` y fallback sin WebGL** en vez de pantalla en negro.
16. **Healthcheck de Pages y del Worker** cada 5 min, con aviso si `/stats` tarda o falla.
17. **Runbook escrito**: rotar `STATS_KEY`, podar D1, publicar, revertir un publish, restaurar `gh-pages`.
18. **Traducir los `assert` restantes** en español en `tools/*.py` (191 líneas). Ruido de diagnóstico, pero
    es lo que lee quien contribuye.
19. **`?v=<build>` en el HTML servido** para invalidar caché del navegador cuando cambie el juego.
20. **`manifest` + caché de modelos** para la segunda visita (PWA-lite, sin service worker complejo).
21. **Límite de `vencidos[]` en el payload**: hoy es la lista completa de criaturas vencidas; con contenido
    nuevo crecerá en cada guardado de 60 s.

---

## Evidencia usada

| Afirmación | Fuente |
|---|---|
| 206 fichas, 202 en nivel 1, 4 caballeros, 0,01 guardianes vencidos | panel `/stats` desplegado (`data.rpg.db`) |
| Sin `onerror` / `unhandledrejection` | `grep -c` sobre `demo/ccarf-arena-demo.html` → 0 |
| Guardado sin copia local, `catch` vacío | `tools/save_patch.py:129-141, 155-178` |
| Guardado cada 60 s | `tools/save_patch.py:185` (`CADA_GUARDADO`) |
| three.js desde unpkg sin SRI | `demo/ccarf-arena-demo.html:730-731` |
| CI solo comprueba existencia y ≥20 modelos | `.github/workflows/publish.yml:39-46` (bloque `Sanity-check`) |
| Publicación por `rsync --delete` sobre `gh-pages` | `.github/workflows/publish.yml:57` (`rsync -a --delete`) |
| `adv_knight.glb` = 3,5 MB; 21-23 MB de modelos | `du -sh demo/models site/models` |
| 41 módulos de parche, 8.371 líneas | `ls tools/*.py` / `wc -l` |
| Sin rate limiting en `/p/<code>` ni en el reino | `grep -n 'rate\|429' sync/worker.js` → sin resultados |
