# El Reino de las Cartas — Anthropic Kingdom

Juego 3D en el navegador (Three.js) para estudiar el **CCAR-F**: cinco dominios, criaturas
que guardan las preguntas del mazo y duelos entre jugadores. Se juega en
<https://argami.github.io/ccarf-rpg/>.

Dos ramas, un repo:

- **`main`** — el código fuente (esto).
- **`gh-pages`** — la web publicada que sirve GitHub Pages. Se genera, no se edita.

La carpeta `site/` es el checkout de `gh-pages`; está ignorada por este árbol.

## Qué hay

```
tools/            los parches que montan el juego, uno por tema
  build_arena.py    ensambla demo/ccarf-arena-demo.html a partir de demo/*.bak + parches
  make_site.py      copia el juego y solo los modelos usados a site/
  probar.py         probador Playwright: entra al juego, ejecuta JS, hace capturas
  i18n.json         tabla de textos es -> en
  landing_template.html   la portada
demo/             el juego compilado, modelos glb y la portada
monstruos/        material de criaturas
assets/           packs originales de modelos (solo los que usa el build)
DESIGN.md         notas de diseño
```

## Construir

```bash
mise exec python@3.14.6 -- python tools/build_arena.py   # -> demo/ccarf-arena-demo.html
mise exec python@3.14.6 -- python tools/make_site.py      # -> site/
```

`build_arena.py` aplica una treintena de `*_patch.py` en orden sobre la plantilla; cada
parche hace una cosa y falla en voz alta si su ancla no aparece exactamente una vez.
Si tocas el juego, casi siempre es un parche nuevo, no editar el HTML a mano.

## Probar

```bash
mise exec python@3.14.6 -- python tools/probar.py --tp 0 300 --wait 5 \
  --js "(()=>({duelo: __sel.estado2().duel}))()" --shot prueba
```

Levanta un servidor local, entra con un código de prueba persistente (`.probe-id`) y
ejecuta los pasos en el orden en que se pasan.

## Publicar

```bash
mise exec python@3.14.6 -- python tools/build_arena.py
mise exec python@3.14.6 -- python tools/make_site.py
cd site && git add -A && git commit -m "..." && git push
```

`site/` empuja a `gh-pages`; GitHub Pages tarda medio minuto en servir el build nuevo.
