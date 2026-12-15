# Revisión de arquitectura — CCAR-F RPG (de POC a producto)

**Fecha:** 2026-12-06
**Autor:** revisión Senior Dev / arquitecto (modo minimax)
**Alcance:** repo `ccarf-rpg` (motor del juego, pipeline de build, contenido, publicación) y Worker
`ccarf-sync` (sync de partidas, presencia, panel privado de stats).
**Método:** inspección del código y del Worker, lectura del pipeline de build, del sistema de guardado y
del sistema de presencia. No se ejecutó el juego de extremo a extremo; las afirmaciones de datos
(206 fichas, 202 en nivel 1) salen del panel `/stats` desplegado.

## Resumen ejecutivo

El motor funciona y la arquitectura es más sólida de lo que sugiere el aspecto "POC": hay carga perezosa de
modelos, guardado con control de revisiones (`rev`), presencia por Durable Object, analítica en AE y un
proceso de publicación automatizado. El problema no es la falta de piezas, es que **las piezas no están
protegidas**: el build depende de un fichero base de 4,8 MB que se sigue editando a mano, no hay un solo
test, cada push a `main` publica, y los datos del juego no sobreviven a una caída de red.

Y el dato de producto que manda sobre todo lo demás: de **206 fichas guardadas, 202 están en nivel 1** y
solo 4 son caballeros. El mayor cuello de botella es el primer minuto de juego, no el motor.

Prioridad de ataque: **P0-1, 2, 3 y 7** (congelar la base, tests, separar CI de CD, escapar los nombres
remotos) dan la red de seguridad para todo lo demás. **P0-9 y P0-10** (instrumentar el aprendizaje y
onboarding) son los que mueven el número de jugadores.

---

## P0 — Inmediato (bloquea escalar)

### 1. Congelar la base y sacarla del camino de edición
- **Problema:** `demo/ccarf-arena-demo.html.bak` (4,8 MB) es la fuente real de la aplicación y sigue siendo
  editable. Cualquier cambio manual en él rompe los 40+ módulos de patch, que fallan con un `assert` sobre
  el ancla (`tools/save_patch.py:311 "save: no encontrado "`). El `.bak` es, de facto, código muerto que
  aún se toca.
- **Cómo:** `.bak` inmutable (`chmod -w` + check en CI que compare su hash con el del último commit);
  todo cambio nuevo entra como módulo de patch con su ancla y su orden explícito.
- **Esfuerzo:** S

### 2. Blindar el pipeline con tests, no con `assert`
- **Problema:** no hay un solo test. `tools/probe.py` es un smoke test que necesita navegador y Worker vivo,
  así que no puede correr en cada commit.
- **Cómo:** (a) *golden file*: hash normalizado del HTML generado, commiteado; falla si el build cambia sin
  review; (b) test de humo headless del HTML construido, sin red; (c) test por módulo: cada ancla debe
  aparecer **exactamente una vez** (evita el fallo ya visto con `tools/lazy_world.py:28`, que era ancla de
  prefijo, y con `tools/inns_patch.py:207`).
- **Esfuerzo:** M

### 3. Separar CI de CD
- **Problema:** cada push a `main` publica. Un cambio que compila pero rompe el juego sale a producción sin
  que nadie lo mire.
- **Cómo:** `ci.yml` (tests + build + diff de fingerprint) bloquea el merge; `publish.yml` solo con
  `workflow_dispatch` o tags. El diff de fingerprint ya existe como prueba (`jsnorm.py`, "identical after
  stripping comments") — falta promoverlo a puerta obligatoria en CI.
- **Esfuerzo:** S

### 4. Rollback de una línea
- **Problema:** `gh-pages` se sobrescribe in situ. Si una build mala pasa los checks, la versión anterior
  desaparece.
- **Cómo:** cada build a tag (`build-<sha>`) + release con el `site/` completo, y `rollback.sh <sha>`.
- **Esfuerzo:** S

### 5. Los datos del juego no sobreviven a una caída de red
- **Problema:** `guardarPartida()` captura el error y comenta *"offline: retried on the next cycle"* — pero
  el estado vive **solo en memoria**. Si el jugador cierra la pestaña sin red, pierde todo lo jugado desde
  el último guardado correcto. El comentario sugiere que el juego no se pierde: solo es cierto mientras la
  pestaña siga abierta.
- **Cómo:** espejo local en `localStorage` con marca de tiempo y subida diferida al volver la red; el
  servidor es la copia autoritativa, no la única.
- **Esfuerzo:** M

### 6. La cuota de D1 se va a agotar
- **Problema:** autosave cada 60 s (`tools/save_patch.py:185 CADA_GUARDADO = 60000`) = 1.440 escrituras por
  jugador y día, contra el plan gratuito de **100.000 filas/día por base D1**, compartido con las flashcards.
  Con ~70 jugadores concurrentes se rompe el guardado de todos.
- **Cómo:** intervalo adaptativo (60 s en movimiento, 5 min en reposo), escribir solo si el payload cambió de
  verdad (hash), y separar "guardado importante" (nivel, muerte, salida) del rutinario.
- **Esfuerzo:** M

### 7. XSS reflejado por nombres de otros jugadores
- **Problema:** el nombre lo elige el cliente (el Worker lo trunca a 18 caracteres pero **no lo sanea**) y se
  pinta con `innerHTML` en `$('dRes')` (`tools/pvp_patch.py:151`, concatena `d.nombres[d.otro]`) y en
  `logLinea` (`tools/action_bar_patch.py:228`, `s.innerHTML = html`). Saltarse el formulario del cliente es
  trivial: basta con abrir el WebSocket con `?n=<payload>`. El truncado limita el payload pero no lo
  impide.
- **Cómo:** escapar siempre en el render (nunca `innerHTML` con datos remotos) y validar en el ingest del
  Worker (solo letras, números y espacios).
- **Esfuerzo:** S

### 8. Versionar y migrar el save
- **Problema:** payload `{v:1, ...}` con restauración dispersa en `if typeof st.lvl === 'number'`. El día que
  se añada un campo, las partidas viejas quedan a medias y no hay red.
- **Cómo:** `v` explícito + cadena de migraciones `v1→v2→…` en el cliente, y conservar el payload crudo en
  D1 para poder reconstruir.
- **Esfuerzo:** M

### 9. Instrumentar el aprendizaje, no solo la sincronización
- **Problema:** AE mide operaciones de sync, no respuestas. **La app no sabe si enseña.** No hay
  aciertos/fallos por dominio ni tiempo por pregunta, así que no hay forma de medir el objetivo del producto.
- **Cómo:** evento por respuesta (dominio, correcta, ms, nº de intentos). Con eso sale el panel de progreso
  local que propuso el análisis inicial del panel de stats, y además se sabe dónde fallan los usuarios.
- **Esfuerzo:** M

### 10. Onboarding y primer minuto
- **Problema:** es el cuello de botella medido (202 de 206 en nivel 1). Entrar al reino no explica qué hacer.
- **Cómo:** guion de los primeros 90 s (hablar con una criatura → responder una → ver EXP → invocar un
  duelo), objetivo visible en el HUD, y un "primer duelo" guiado que lleve a otro jugador.
- **Esfuerzo:** M

---

## P1 — Medio (1-2 meses)

**11. Fuente única de contenido.** El `POOL` de preguntas está embebido en el HTML; las flashcards tienen
`cards/cards.json`. Dos copias del mismo temario divergen. → El RPG consume `cards.json` en build y genera el
pool. *M*

**12. i18n con claves, no con traducción por coincidencia de texto.** El `DICC` traduce cadenas exactas
español→inglés: cualquier texto nuevo se queda en español **en silencio**. → Mover todo a `i18n.json` con
claves (`kIdioma.pvp.duel`) y un check en CI que detecte español fuera del diccionario. *M*

**13. Accesibilidad: los dominios se distinguen solo por color.** `DOM_COLOR` es la única señal de dominio;
para daltónicos es ilegible. → Forma/patrón por dominio o etiqueta de texto sobre la criatura, y contraste
alto en el HUD. *M*

**14. Errores silenciosos.** No hay `window.onerror` ni `unhandledrejection`: una excepción tumba el juego y
el usuario solo ve una pantalla negra. → Handler global con toast "recargar" + beacon al Worker con rate
limit, para enterarte de la caída el mismo día. *S*

**15. Rendimiento en móvil.** 563 KB de HTML + 22 MB de `.glb`. Hay carga perezosa (`tools/lazy_models.py`),
pero falta medir: primer frame, memoria, FPS en un móvil medio. → Cache headers largos e inmutables para los
`.glb` (el hash ya va en el nombre), precargar solo la primera zona, `performance.mark`. *M*

**16. Modo offline / PWA.** No hay service worker ni manifest: con red intermitente el juego no arranca. →
Manifest + SW que cachea shell y modelos ya vistos. *M*

**17. Recuperar una partida perdida sin cuenta.** El código de 10 caracteres es la única credencial y, si se
pierde, no hay vuelta atrás. → Reenvío a sí mismo por correo (enlace con el código) o QR; sin cuenta, solo
rescate del código. *M*

**18. Reto diario y motivo para volver.** No hay nada que haga que un jugador vuelva mañana. → Reto diario de
5 preguntas con semilla por fecha (regla UTC/local explícita), con racha. *M*

**19. Descubrimiento de otros jugadores.** La presencia existe, pero dos jugadores pueden no cruzarse nunca.
→ HUD con "N jugadores cerca", Reto por nombre y matchmaking por nivel. *M*

**20. Pipeline de ingestión de contenido.** Meter 347 preguntas es un fichero; meter 2.000 es un problema. →
Fuente → validación → dedupe → build, como en las flashcards. *M*

**21. IaC y entornos.** El Worker se despliega a mano (`npx wrangler deploy`). → Entornos `preview` y
`production` con bindings separados, y deploy desde CI con tag. *S*

---

## P2 — Pequeño (pulido, barato)

**22. Ruta absoluta en `tools/make_map.py:19`** (`/Users/argami/.hermes/cache/scratch/mapa_cols.json`): en CI
o en otro portátil el build de mapa revienta. → Ruta relativa o fichero en el repo. *S*

**23. `__pycache__` dentro de `tools/`** (ignorado por git pero ensucia el árbol) → `PYTHONPYCACHEPREFIX` o
pre-commit. *S*

**24. Cachés HTTP en `gh-pages`**: `.glb` y `game.html` con `Cache-Control` distinto (modelos inmutables,
HTML no) y `no-cache` para el redirect `juego.html`. *S*

**25. Favicon y Open Graph** con imagen del juego (`hero.jpg` ya existe), título y descripción por idioma en la
portada bilingüe. *S*

**26. README de gameplay**: qué es cada dominio, cómo se sube de nivel, qué es un guardián. Hoy solo el panel
privado de stats lo cuenta. *S*

**27. Pantalla de ayuda en el juego**: ya existe `?`; falta una pantalla de "primer minuto" que lo combine. *S*

**28. Lint y formateo automáticos** (`ruff`/`black`) y `pre-commit` con el chequeo de fingerprint. *S*

**29. Traducir los `assert` en español** de los módulos de patch (~190 líneas de diagnóstico). No los ve
nadie, pero delatan el idioma interno. *S*

**30. Presets de calidad gráfica** (alto/medio/bajo: sombras, antialias, densidad de partículas) para
móviles. *M*

---

## Verificaciones realizadas

| Comprobación | Resultado |
|---|---|
| Tests existentes en el repo | Ninguno (solo `tools/probe.py`, que necesita navegador + Worker) |
| Rutas absolutas en código de build | 1 (`tools/make_map.py:19`) |
| Tamaño de la base de parches | 4,8 MB (`demo/ccarf-arena-demo.html.bak`), salida 563 KB |
| Modelos publicados | 23 MB en `demo/models`, 21 MB en `site/models` |
| Cadencia de guardado | 60 s, solo si `sucio` (`tools/save_patch.py:185-188`) |
| Fallback offline del save | No existe: el estado solo vive en memoria |
| Nombres remotos en `innerHTML` | Sí: `tools/pvp_patch.py:151`, `tools/action_bar_patch.py:228` |
| Service worker / manifest | No existen |
| Manejo global de errores | No existe |
| Diferencia de pipeline | `jsnorm.py` demuestra igualdad tras quitar comentarios (herramienta útil, no integrada en CI) |
