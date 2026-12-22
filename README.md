# El Reino de las Cartas — Anthropic Kingdom

A 3D game in the browser (Three.js) for studying the **CCAR-F**: five domains, creatures that hold
the deck's questions, and duels between players. Play it at
<https://argami.github.io/ccarf-rpg/>.

Two branches, one repo:

- **`main`** — the source code (this one).
- **`gh-pages`** — the published site that GitHub Pages serves. Generated, never edited by hand.

The `site/` folder is a checkout of `gh-pages`; it is ignored by this tree.

## What is here

```
tools/            the patches that assemble the game, one per topic
  build_arena.py    builds demo/ccarf-arena-demo.html from demo/*.bak + patches
  make_site.py      copies the game and only the models it uses into site/
  make_map.py       bakes the zone map (demo/map.json) and the map page
  probe.py          Playwright prober: opens the game, runs JS, takes screenshots
  i18n.json         es -> en text table (the Spanish strings are the keys, on purpose)
  landing_template.html   the landing page
demo/             the built game, the glb models and the landing assets
creatures/        creature material: previews, contact sheet and catalogue (dev only)
assets/           original model packs, only the ones the build uses (dev only)
DESIGN.md         design notes
```

## Gameplay, and the cheat path we accept

Everything the game asks ships with the page: the 301 questions with their correct answers (`const
POOL`, ~56 % of the HTML) and the save the player uploads. For a study game that is a design choice,
not a defect — devtools can read an answer and force a PvP round, and nobody is ranked against anybody.
The decision, its measurements and the recipe to close it if PvP ever carries a prize:
[`docs/20261222/p1-29-cheat-path.md`](docs/20261222/p1-29-cheat-path.md).

## Build

```bash
mise exec python@3.14.6 -- python tools/build_arena.py   # -> demo/ccarf-arena-demo.html
mise exec python@3.14.6 -- python tools/make_site.py     # -> site/
```

`build_arena.py` applies about thirty `*_patch.py` modules in order over the template; each patch
does one thing and fails loudly if its anchor does not appear exactly once. If you touch the game,
it is almost always a new patch, not a hand edit of the HTML.

## Probe

```bash
mise exec python@3.14.6 -- python tools/probe.py --tp 0 300 --wait 5 \
  --js "(()=>({duel: __sel.estado2().duel}))()" --shot check
```

It starts a local server, joins with a persistent test code (`.probe-id`) and runs the steps in the
order they are given. `--source site` points it at `site/game.html` instead of the demo build.

## Publish

Just push the code:

```bash
git add -A && git commit -m "..." && git push origin main
```

The `.github/workflows/publish.yml` workflow builds the game, stages it into `gh-pages` and GitHub
Pages serves it half a minute later. If the build comes out empty or short of models, the job fails
and publishes nothing: the previous site stays up.

The entry point is `game.html`. `juego.html` is kept as a permanent redirect to it, because that URL
was shared before the rename.

Every build carries its own stamp in the HTML, which is the cheapest way to know what the site is
serving:

```bash
curl -s https://argami.github.io/ccarf-rpg/game.html | grep -o '<!-- build [^>]*-->'
```

Publishing by hand still works (`build_arena` + `make_site` + commit inside `site/` and push to
`gh-pages`), but run `git -C site pull` first or you will overwrite what the bot pushed.
