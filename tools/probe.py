#!/usr/bin/env python3
"""Game test bench: a single script for everything.

Spins up a local server, opens the game in Chromium, creates a character and
runs the steps you pass in, in order. Steps repeat as many times as you like
and run left to right.

  --tp X Z          teleports the player (waits 1.5 s for the zone to load)
  --look YAW        aims the camera (radians; 0 looks at -Z)
  --js "EXPR"       evaluates a JS expression inside the page and prints the result
  --walk W SEG      holds the W key down for SEG seconds
  --wait SEG        waits
  --waitfor EXPR SEGS  polls EXPR every 100 ms and prints how long it took: the
                    stopwatch for "when did this happen" (a TIMEOUT is printed too)
  --ev              records POST /ev and answers 204 locally, printing every
                    funnel payload: the milestones without writing Analytics rows
  --click X Y       clicks at screen coordinates (pointerdown + pointerup)
  --shot NAME       saves a capture to $SCRATCH/NAME.png (or to --out)
  --duel-close      closes the duel if one is open (so it does not cover the capture)
  --offline ON|OFF  toggles Chromium's offline mode mid-run (save-outbox tests)
  --reload          reloads the page and waits for the boot again (outbox flush)
  --peer ID         opens a second browser context (a second player) next to the
                    main one, for presence and PvP checks; --peer-js EXPR drives it
  --puts            counts PUT requests to the sync worker from the start and prints
                    the running total on each --puts step (also one final line)
  --contrast        measures WCAG AA contrast of every HUD text over the terrain
                    behind it (screenshot with the chrome hidden, per-pixel
                    background, worst case across the box), opens the full map so
                    its footer and legend are read in the state where they exist,
                    and exits 1 on any failure or unmeasurable text

  --net NAME        prints the network weight seen since the page started (per file,
                    grouped, with the models/ subtotal) and saves NAME.net.json

Examples:
  # a single question
  mise exec python@3.14.6 -- python tools/probe.py --js "__dbg.me.pos.toArray()"

  # cross the bridge and photograph it
  mise exec python@3.14.6 -- python tools/probe.py \
      --tp -123 -145 --look 0.94 --js "__dbg.mundo.suelo(-123,-145)" \
      --walk w 4 --shot puente

  # is anything blocking at a given point?
  mise exec python@3.14.6 -- python tools/probe.py \
      --js "__dbg.cols.filter(c=>Math.hypot(c.x+123.6,c.z+144.9)<3).length"

Startup options:
  --source demo|site   which HTML to serve (demo by default, the freshly built one)
  --player ID          forces a different identifier (by default, the one in .probe-id)
  --out DIR            capture folder (Hermes scratch by default)
  --headed             opens the window instead of running headless
  --timeout SEG        global limit (180 by default)
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = {
    "demo": (os.path.join(ROOT, "demo"), "ccarf-arena-demo.html"),
    "site": (os.path.join(ROOT, "site"), "game.html"),
}
SCRATCH = os.environ.get("BH_AGENT_WORKSPACE") or os.path.join(tempfile.gettempdir(), "probe-ccarf")
ID_FILE = os.path.join(ROOT, ".probe-id")


def probe_id(force=None):
    """A single identifier for all tests: generated on first use and reused
    forever after, so no orphan names are left behind in saves and presence."""
    if force:
        return force
    if os.path.exists(ID_FILE):
        v = open(ID_FILE).read().strip()
        if v:
            return v
    import random
    alfabeto = "ACDEFGHJKLMNPQRSTUVWXYZ23456789"
    v = "PROBE" + "".join(random.choice(alfabeto) for _ in range(3))
    open(ID_FILE, "w").write(v + "\n")
    return v


def serve(source):
    """Static server on a free port; returns (process, url)."""
    folder, page = SRC[source]
    if not os.path.exists(os.path.join(folder, page)):
        sys.exit("%s/%s does not exist — build first with tools/build_arena.py" % (folder, page))
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    proc = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                            cwd=folder, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = "http://127.0.0.1:%d/%s" % (port, page)
    for _ in range(50):
        try:
            urllib.request.urlopen(url, timeout=0.5)
            return proc, url
        except Exception:
            time.sleep(0.1)
    proc.terminate()
    sys.exit("the local server did not start")


# HUD texts the accessibility card measures: (label, selector, threshold).
# 4.5 is WCAG AA for normal text, 3.0 for large text (>=18.66 px, or >=14 px bold).
HUD_TEXTS = [
    ("hud level",         "#hLvl",          4.5),
    ("hud name",          "#hName",         4.5),
    ("hud claudes",       "#hCoins",        4.5),
    ("hud bar labels",    "#hud .lbl",      4.5),
    ("hud bar numbers",   "#hud .num",      4.5),
    ("zone badge",        "#mmZona .badge span", 4.5),
    ("log line",          "#log .ln",       4.5),
    # the two glyph buttons are `disabled` unless a rival is at hand or you are in a
    # duel; WCAG 1.4.3 leaves inactive components out, so their glyph is exempt and
    # the caption of the always-available small buttons is what gets measured
    ("action bar glyph",  "#barra .b .gl",  4.5),
    ("action bar caption", "#barra .b small", 4.5),
]

# HUD texts that only exist with the full map open: the footer hint is empty in the small
# panel and the legend only shows under the pointer. Measuring them with the map closed
# reports "not visible" and proves nothing, so the gate opens the map (KeyM is a real user
# path) and points at a region before reading them.
HUD_MAPA = [
    ("minimap footer",    "#mini .mmpie",   4.5),
    ("minimap legend",    "#mmLeyenda",     4.5),
]

# text that cannot reach AA by design: reported with its ratio, not counted as a failure
HUD_EXENTOS = {
    "log line": "the log is frameless until hovered (product decision); only a halo "
                "separates it from the terrain. Its hover state is measured apart",
    "action bar glyph": "the duel and flee glyphs are disabled (WCAG 1.4.3 excludes "
                        "inactive components): they only light up with a rival at hand "
                        "or inside a duel",
}

# measured a second time with the pointer on them: hovering the log gives it a solid panel
HUD_HOVER = [
    ("log line (hover)",  "#log .ln",       4.5),
]

_SONDA_JS = """(sels) => sels.map(([label, sel, umbral]) => {
  const el = document.querySelector(sel);
  if(!el) return {label, sel, umbral, missing: true};
  const r = el.getBoundingClientRect();
  const cs = getComputedStyle(el);
  return {label, sel, umbral, rect: [r.x, r.y, r.width, r.height],
          color: cs.color, opacity: parseFloat(cs.opacity || '1'),
          fontSize: parseFloat(cs.fontSize), fontWeight: cs.fontWeight,
          shadow: cs.textShadow || 'none'};
})"""


def _rgb(txt):
    """'rgba(12, 34, 56, 0.7)' -> (12, 34, 56, 0.7). Canvas colours are sRGB 0-255."""
    import re as _re
    v = [float(x) for x in _re.findall(r'[0-9.]+', txt or '')]
    while len(v) < 3:
        v.append(0.0)
    if len(v) < 4:
        v.append(1.0)
    return tuple(v[:4])


def _luminancia(rgb):
    """WCAG relative luminance of an sRGB colour (0-255)."""
    def canal(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * canal(rgb[0]) + 0.7152 * canal(rgb[1]) + 0.0722 * canal(rgb[2])


def _sobre(fg, bg):
    """Composites fg (r,g,b,a) over the opaque colour bg (r,g,b)."""
    a = fg[3]
    return tuple(fg[i] * a + bg[i] * (1 - a) for i in range(3))


def _ratio(l1, l2):
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _pasada_contraste(pg, entradas):
    """One measurement pass over `entradas` = [(label, selector, AA threshold)].

    Returns (medidos, fallos, sin_medir): an entry the pass could not render is *not* a
    pass -- it is counted apart so a skipped box can never hide inside a clean total.
    """
    import io
    from PIL import Image

    sonda = pg.evaluate(_SONDA_JS, [list(e) for e in entradas])
    # the text goes, everything else stays: the backdrop must be the real one
    regla = ",".join(d["sel"] + "," + d["sel"] + " *" for d in sonda if not d.get("missing"))
    pg.add_style_tag(content=regla + "{color:transparent!important;text-shadow:none!important}")
    pg.wait_for_timeout(250)
    fondo = Image.open(io.BytesIO(pg.screenshot())).convert("RGB")
    pg.evaluate("()=>{const s=document.querySelectorAll('style');"
                "for(const e of s) if(e.textContent.includes('color:transparent!important;"
                "text-shadow:none!important')) e.remove();}")

    esc = fondo.width / pg.viewport_size["width"]      # screenshot px per CSS px
    medidos, fallos, sin_medir = 0, 0, 0
    for d in sonda:
        if d.get("missing"):
            print("[contrast] %-18s %-22s %7s %5s  %s" %
                  (d["label"], d["sel"], "-", "n/a", "not in the DOM"), flush=True)
            sin_medir += 1
            continue
        x, y, w, h = d["rect"]
        if w < 1 or h < 1:
            print("[contrast] %-18s %-22s %7s %5s  %s" %
                  (d["label"], d["sel"], "-", "n/a", "not visible"), flush=True)
            sin_medir += 1
            continue
        # inset the crop: borders and rounded corners are not the surface the glyph sits on
        dentro = max(1.0, min(w, h) * 0.15)
        x0 = max(0, int((x + dentro) * esc)); y0 = max(0, int((y + dentro) * esc))
        x1 = min(fondo.width, int((x + w - dentro) * esc))
        y1 = min(fondo.height, int((y + h - dentro) * esc))
        parche = fondo.crop((x0, y0, max(x0 + 1, x1), max(y0 + 1, y1)))
        lums = sorted(_luminancia(px) for px in parche.getdata())
        muestras = [lums[int(len(lums) * p)] for p in (0.05, 0.5, 0.95)]

        color = _rgb(d["color"])
        peor, fondo_peor = 9e9, None
        for lf in muestras:                             # one grey stand-in per percentile
            g = int(round(255 * (12.92 * lf if lf <= 0.0031308
                                 else 1.055 * lf ** (1 / 2.4) - 0.055)))
            base = [float(g)] * 3
            texto = _sobre((color[0], color[1], color[2], color[3] * d["opacity"]), base)
            r = _ratio(_luminancia(texto), _luminancia(base))
            if r < peor:
                peor, fondo_peor = r, base
        exento = HUD_EXENTOS.get(d["label"])
        ok = peor >= d["umbral"]
        medidos += 1
        if not ok and not exento:
            fallos += 1
        print("[contrast] %-18s %-22s %6.2f %5s  rgb(%3d,%3d,%3d) %.0fpx/%s%s" % (
            d["label"], d["sel"], peor,
            "ok" if ok else ("exempt" if exento else "FAIL"),
            fondo_peor[0], fondo_peor[1], fondo_peor[2],
            d["fontSize"], d["fontWeight"],
            "" if d["shadow"] == "none" else " +shadow"), flush=True)
        if exento:
            print("[contrast]   note: " + exento, flush=True)
    return medidos, fallos, sin_medir


_MAPA_ABIERTO_JS = ("()=>{const m=document.getElementById('mini');"
                    "return !!(m && m.classList.contains('big'));}")


def _abrir_mapa(pg):
    """Opens the full map with M and puts the pointer over a domain.

    Returns True when the footer and the legend really render (map open, a region under the
    pointer). Never fakes the state with classList: M is the path a player takes, so the
    gate measures the same DOM the player sees.
    """
    try:
        ya_abierto = pg.evaluate(_MAPA_ABIERTO_JS)
        if not ya_abierto:
            pg.keyboard.press("KeyM")
            pg.wait_for_timeout(800)
        if not pg.evaluate(_MAPA_ABIERTO_JS):
            print("[contrast] the map did not open with M", flush=True)
            return False
        r = pg.evaluate("()=>{const r=document.getElementById('mini')"
                        ".getBoundingClientRect();return [r.x,r.y,r.width,r.height];}")
        # the legend only appears while a domain is under the pointer; the centre of the map
        # is the player's own tile, so sweep a few points around it until one lights up
        for fx, fy in ((.30, .32), (.68, .30), (.30, .70), (.68, .70), (.5, .20), (.5, .80)):
            pg.mouse.move(r[0] + r[2] * fx, r[1] + r[3] * fy)
            pg.wait_for_timeout(260)
            if pg.evaluate("()=>{const l=document.getElementById('mmLeyenda');"
                           "return !!(l && l.classList.contains('on'));}"):
                z = pg.evaluate("()=>{const l=document.getElementById('mmLeyenda');"
                                "return (l.textContent || '').trim();}")
                print("[contrast] map open, legend on: " + z[:60], flush=True)
                return True
        print("[contrast] the map opened but no domain showed its legend", flush=True)
        return False
    except Exception as e:
        print("[contrast] could not open the map: " + str(e)[:80], flush=True)
        return False


def _cerrar_mapa(pg):
    """Puts the map back as it was found, so later steps photograph the usual screen."""
    try:
        if pg.evaluate(_MAPA_ABIERTO_JS):
            pg.keyboard.press("KeyM")
            pg.wait_for_timeout(500)
        pg.mouse.move(4, 4)
    except Exception:
        pass


def medir_contraste(pg):
    """WCAG AA check of the HUD over the surface it is really drawn on.

    Only the glyphs are made transparent (panels, minimap, action bar and the
    3D scene keep painting), so every text box is compared against the actual
    pixels behind it -- translucent panel over snow, minimap under the zone
    badge, bare savanna under the log -- worst case across the 5th/50th/95th
    luminance percentile of that patch. The frameless log is measured twice:
    at rest (exempt, documented) and hovered, where it must pass. The map footer
    and the hover legend are measured with the full map open, the only state in
    which they render; a box the gate cannot render counts as a failure, never
    as a silent pass.
    """
    # the log has no lines at the start of a session: seed one so its colour is
    # measurable, and take it out again at the end
    if pg.evaluate("()=>{const l=document.getElementById('log'); if(!l) return false;"
                   "if(l.querySelector('.ln')) return false;"
                   "const d=document.createElement('div'); d.className='ln win';"
                   "d.textContent='contrast test'; d.dataset.contraste='1';"
                   "l.appendChild(d); return true;}"):
        print("[contrast] log: sample line injected for the measurement", flush=True)

    print("[contrast] %-18s %-22s %7s %5s  %s" %
          ("element", "text", "ratio", "AA", "background"), flush=True)
    medidos, fallos, sin_medir = _pasada_contraste(pg, HUD_TEXTS)

    try:
        pg.hover("#log", timeout=3000)
        pg.wait_for_timeout(350)
        m, f, s = _pasada_contraste(pg, HUD_HOVER)
        medidos, fallos, sin_medir = medidos + m, fallos + f, sin_medir + s
        pg.mouse.move(4, 4)
    except Exception as e:
        print("[contrast] could not hover the log: " + str(e)[:80], flush=True)
        sin_medir += len(HUD_HOVER)

    if _abrir_mapa(pg):
        m, f, s = _pasada_contraste(pg, HUD_MAPA)
        medidos, fallos, sin_medir = medidos + m, fallos + f, sin_medir + s
    else:
        print("[contrast] minimap footer and legend were not measured", flush=True)
        sin_medir += len(HUD_MAPA)
    _cerrar_mapa(pg)

    total = len(HUD_TEXTS) + len(HUD_HOVER) + len(HUD_MAPA)
    print("[contrast] %d/%d measured · %d below AA · %d not measured (exemptions: %s)" % (
        medidos, total, fallos, sin_medir, ", ".join(HUD_EXENTOS) or "none"), flush=True)
    if sin_medir:
        print("[contrast] a box the gate could not render is not a pass: %d unmeasured "
              "count as failures" % sin_medir, flush=True)
    pg.evaluate("()=>{document.querySelectorAll('[data-contraste]')"
                ".forEach(e=>e.remove());}")
    return fallos + sin_medir

def red(n):
    """Bytes as a short human figure (KB/MB with one decimal)."""
    if n >= 1024 * 1024:
        return "%.2f MB" % (n / 1048576.0)
    if n >= 1024:
        return "%.1f KB" % (n / 1024.0)
    return "%d B" % n


def informe_red(registro, nombre, out):
    """Prints the network weight and saves it as JSON for comparing before/after.

    Each entry is (url, resource_type, bytes); the report groups by folder so
    the models/ subtotal — the number that matters for the first load — shows up
    on its own line instead of hidden among vendor files.
    """
    total = sum(b for _u, _t, b in registro)
    grupos, modelos = {}, {"__n": 0, "__b": 0}
    for url, tipo, size in registro:
        ruta = url.split("?")[0]
        rel = ruta.split("/", 3)[-1] if "://" in ruta else ruta
        clave = rel.rsplit("/", 1)[0] + "/" if "/" in rel else "(root)"
        g = grupos.setdefault(clave, {"n": 0, "b": 0})
        g["n"] += 1
        g["b"] += size
        if "/models/" in "/" + rel:
            modelos["__n"] += 1
            modelos["__b"] += size
    print("[net] %s: %d requests, %s total" % (nombre, len(registro), red(total)), flush=True)
    for clave in sorted(grupos, key=lambda k: -grupos[k]["b"]):
        g = grupos[clave]
        print("[net]   %-34s %3d files %10s" % (clave[:34], g["n"], red(g["b"])), flush=True)
    print("[net] models/ subtotal: %d files, %s" % (modelos["__n"], red(modelos["__b"])), flush=True)
    for url, tipo, size in sorted(registro, key=lambda r: -r[2])[:8]:
        print("[net]   %10s  %s" % (red(size), url.split("/", 3)[-1][:96]), flush=True)
    ruta = os.path.join(out, nombre + ".net.json")
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump({"total": total, "models_bytes": modelos["__b"],
                   "models_files": modelos["__n"],
                   "requests": [{"url": u, "type": t, "bytes": b} for u, t, b in registro]},
                  fh, indent=1)
    print("[net] saved " + ruta, flush=True)


def boot(pg, player, timeout_ms=45000):
    """Waits for the loading screen to finish: either you are already in the kingdom
    (save recovered from localStorage) or the portal to create a character shows up."""
    pg.wait_for_function(
        "(()=>{const l=document.getElementById('load');"
        "return !l || l.classList.contains('off');})()", timeout=timeout_ms)
    if pg.evaluate("!!(window.__sel && __sel.estado2 && __sel.estado2().jugando)"):
        print("[boot] save recovered from the browser", flush=True)
        pg.wait_for_timeout(2500)
        for sel in ("#ccClose", "#close", "#ok"):
            try:
                pg.eval_on_selector(sel, "e=>e.click()")
            except Exception:
                pass
        pg.wait_for_timeout(600)
        return
    pg.wait_for_function(
        "(()=>{const g=document.getElementById('gate');"
        "return g && !g.classList.contains('off');})()", timeout=timeout_ms)
    pg.click("#gtNew")
    pg.wait_for_selector("#cgName", timeout=timeout_ms)
    pg.fill("#cgName", player)
    pg.click("#cgGo")
    pg.wait_for_function("window.__dbg && __dbg.me", timeout=timeout_ms)
    pg.wait_for_timeout(4000)                      # models and first zone
    for sel in ("#ccClose", "#close", "#ok"):     # closes the code modal
        try:
            pg.eval_on_selector(sel, "e=>e.click()")
        except Exception:
            pass
    pg.wait_for_timeout(800)


def main(argv):
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--source", default="demo", choices=sorted(SRC))
    ap.add_argument("--player", default=None, help="by default, the single test identifier")
    ap.add_argument("--out", default=SCRATCH)
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--timeout", type=float, default=180)
    ap.add_argument("--tp", nargs=2, action="append", metavar=("X", "Z"))
    ap.add_argument("--look", type=float, action="append")
    ap.add_argument("--js", action="append", default=[])
    ap.add_argument("--walk", nargs=2, action="append", metavar=("KEY", "SEG"))
    ap.add_argument("--wait", type=float, action="append")
    ap.add_argument("--click", nargs=2, action="append", metavar=("X", "Y"))
    ap.add_argument("--shot", action="append", default=[])
    ap.add_argument("--duel-close", action="store_true")
    ap.add_argument("--offline", action="append", metavar="ON|OFF",
                    help="toggles Chromium's offline mode mid-run (outbox tests)")
    ap.add_argument("--reload", action="store_true",
                    help="reload step: page reload + boot again (outbox flush)")
    ap.add_argument("--puts", action="store_true",
                    help="count PUT requests to the sync worker; each --puts step prints the total")
    ap.add_argument("--shot-boot", default=None, metavar="NAME",
                    help="captures the loading screen before entering")
    ap.add_argument("--code", default=None, metavar="CODE",
                    help="seeds a code into localStorage before loading "
                         "(tests the 'I already have a save' path)")
    ap.add_argument("--log-put", action="store_true",
                    help="prints the version, per-domain counters, size and vencidos of "
                         "every GET/PUT payload to /p/<code>")
    ap.add_argument("--peer", action="append", metavar="ID",
                    help="opens a second browser context (a second player) next to the "
                         "main one, for presence and PvP checks")
    ap.add_argument("--peer-js", action="append", default=[], metavar="EXPR",
                    help="evaluates an expression inside the peer page")
    ap.add_argument("--contrast", action="store_true",
                    help="measures WCAG AA contrast of the HUD over the scene behind it")
    ap.add_argument("--waitfor", action="append", nargs=2, default=[],
                    metavar=("EXPR", "SEGS"),
                    help="polls EXPR until it is truthy (or SEGS elapse) and prints "
                         "how long it took: the stopwatch for 'when did this happen'")
    ap.add_argument("--ev", action="store_true",
                    help="records POST /ev and answers 204 locally instead of sending it: "
                         "the funnel payload without writing Analytics Engine rows")

    ap.add_argument("--net", action="append", metavar="NAME",
                    help="prints the network weight seen so far and saves NAME.net.json")
    # steps run in the order they appear on the command line:
    # argparse would group them by type, so the sequence is read from argv
    args = ap.parse_args(argv)
    i, cola = 0, []
    while i < len(argv):
        a = argv[i]
        if a in ("--tp", "--walk", "--click"):
            cola.append((a, argv[i + 1:i + 3])); i += 3
        elif a in ("--look", "--wait"):
            cola.append((a, [argv[i + 1]])); i += 2
        elif a in ("--js", "--shot", "--peer", "--peer-js", "--net"):
            cola.append((a, [argv[i + 1]])); i += 2
        elif a == "--waitfor":
            cola.append((a, argv[i + 1:i + 3])); i += 3
        elif a == "--ev":
            cola.append((a, [])); i += 1
        elif a == "--offline":
            cola.append((a, [argv[i + 1]])); i += 2
        elif a in ("--reload", "--puts", "--contrast"):
            cola.append((a, [])); i += 1
        else:
            i += 1

    os.makedirs(args.out, exist_ok=True)
    from playwright.sync_api import sync_playwright

    srv, url = serve(args.source)
    fallos_contraste = 0
    try:
        with sync_playwright() as p:
            # the cached binary does not always match the pinned Playwright
            # revision: PROBE_CHROME points at the headless shell in the cache
            exe = os.environ.get("PROBE_CHROME") or None
            b = p.chromium.launch(headless=not args.headed,
                                  executable_path=exe,
                                  args=["--use-gl=angle", "--use-angle=metal"])
            pg = b.new_page(viewport={"width": 1280, "height": 860})
            if args.code:
                pg.add_init_script(
                    "localStorage.setItem('ccarf_rpg_sync_v1',"
                    "JSON.stringify({code:%r,rev:0,last:Date.now()}))" % args.code)
            errores = []
            peer = {"ctx": None, "pg": None}
            pg.on("pageerror", lambda e: errores.append(str(e)[:300]))
            red_net = []          # (url, resource_type, bytes) for --net

            def anotar_red(resp):
                try:
                    if "://" not in resp.url or resp.url.startswith("data:"):
                        return
                    cabeceras = resp.headers or {}
                    crudo = cabeceras.get("content-length")
                    size = int(crudo) if crudo else 0
                    if not size:
                        try:
                            size = len(resp.body())
                        except Exception:
                            size = 0
                    red_net.append((resp.url, resp.request.resource_type, size))
                except Exception:
                    pass

            pg.on("response", anotar_red)
            if args.log_put:
                def registrar_salida(req):
                    try:
                        if req.method.upper() == "PUT" and "/p/" in req.url:
                            body = json.loads(req.post_data or "{}")
                            pay = body.get("payload") or {}
                            print("[put] code=%s rev=%s v=%s dominio=%s bytes=%d vencidos=%s fallos=%d" % (
                                req.url.rsplit("/p/", 1)[-1], body.get("rev"),
                                pay.get("v"), json.dumps(pay.get("dominio")),
                                len(json.dumps(pay)), json.dumps(pay.get("vencidos")),
                                len(pay.get("fallos") or [])), flush=True)
                    except Exception as e:
                        print("[put] unreadable: " + str(e)[:80], flush=True)

                def registrar_entrada(resp):
                    try:
                        req = resp.request
                        if req.method.upper() == "GET" and "/p/" in req.url and resp.status == 200:
                            body = json.loads(resp.text() or "{}")
                            pay = body.get("payload") or {}
                            print("[get] code=%s rev=%s v=%s dominio=%s bytes=%d vencidos=%s fallos=%d" % (
                                req.url.rsplit("/p/", 1)[-1], body.get("rev"),
                                pay.get("v"), json.dumps(pay.get("dominio")),
                                len(json.dumps(pay)), json.dumps(pay.get("vencidos")),
                                len(pay.get("fallos") or [])), flush=True)
                    except Exception:
                        pass

                pg.on("request", registrar_salida)
                pg.on("response", registrar_entrada)
            cuenta = [0]
            fallos_contraste = 0
            if "--ev" in argv:        # the funnel payloads, kept out of Analytics Engine
                def guardar_ev(route):
                    try:
                        cuerpo = json.loads(route.request.post_data or "{}")
                        print("[ev] %s d=%s b=%s" % (
                            cuerpo.get("ev"), json.dumps(cuerpo.get("d")),
                            json.dumps(cuerpo.get("b"))), flush=True)
                    except Exception as e:
                        print("[ev] unreadable: " + str(e)[:80], flush=True)
                    route.fulfill(status=204, body="")
                pg.route("**/ev", guardar_ev)
            if "--puts" in argv:      # every PUT to the player code endpoint writes one D1 row
                def cuenta_put(req):
                    try:
                        if req.method == "PUT" and "/p/" in req.url:
                            cuenta[0] += 1
                    except Exception:
                        pass
                pg.on("request", cuenta_put)
            t0 = time.time()
            # with --shot-boot we do not wait for the load event: the module uses
            # top-level await and load fires once the portal is already visible
            pg.goto(url, wait_until="commit" if args.shot_boot else "load")
            quien = probe_id(args.player)
            print("[id] " + quien, flush=True)
            if args.shot_boot:
                pg.wait_for_timeout(int(os.environ.get('BOOT_SHOT_MS', '120')))
                ruta = os.path.join(args.out, args.shot_boot + ".png")
                os.makedirs(args.out, exist_ok=True)
                pg.screenshot(path=ruta)
                print("[shot] " + ruta, flush=True)
                pg.wait_for_load_state()
            boot(pg, quien)

            for nombre, vals in cola:
                if time.time() - t0 > args.timeout:
                    print("[probe] limit of %.0f s reached" % args.timeout, flush=True)
                    break
                if nombre == "--tp":
                    x, z = float(vals[0]), float(vals[1])
                    pg.evaluate("([x,z])=>__dbg.me.pos.set(x,0,z)", [x, z])
                    pg.wait_for_timeout(1500)
                    print("[tp] %.1f %.1f -> y=%.2f" % (
                        x, z, pg.evaluate("+__dbg.me.root.position.y.toFixed(2)")), flush=True)
                elif nombre == "--look":
                    pg.evaluate("v=>{__dbg.camYaw=+v}", float(vals[0]))
                    pg.wait_for_timeout(250)
                elif nombre == "--walk":
                    tecla, seg = vals[0], float(vals[1])
                    pg.keyboard.down(tecla)
                    pg.wait_for_timeout(int(seg * 1000))
                    pg.keyboard.up(tecla)
                    pg.wait_for_timeout(300)
                    print("[walk] %s %.1f s -> %s" % (
                        tecla, seg,
                        pg.evaluate("__dbg.me.pos.toArray().map(v=>+v.toFixed(1))")), flush=True)
                elif nombre == "--wait":
                    pg.wait_for_timeout(int(float(vals[0]) * 1000))
                elif nombre == "--js":
                    print("[js] %s = %s" % (vals[0][:90], pg.evaluate(vals[0])), flush=True)
                elif nombre == "--waitfor":
                    expr, limite = vals[0], float(vals[1])
                    t1 = time.time()
                    ok, valor = False, None
                    while time.time() - t1 < limite:
                        try:
                            valor = pg.evaluate(expr)
                        except Exception as e:
                            valor = "error: " + str(e)[:80]
                        if valor:
                            ok = True
                            break
                        pg.wait_for_timeout(100)
                    print("[waitfor] %s -> %s after %.2f s (%s)" % (
                        expr[:70], json.dumps(valor), time.time() - t1,
                        "true" if ok else "TIMEOUT"), flush=True)
                elif nombre == "--peer":
                    if peer["ctx"] is not None:
                        raise SystemExit("--peer opens a single second player")
                    ctx = b.new_context(viewport={"width": 1280, "height": 860})
                    ppg = ctx.new_page()
                    ppg.on("pageerror",
                           lambda e: errores.append("peer: " + str(e)[:200]))
                    ppg.goto(url, wait_until="load")
                    boot(ppg, vals[0])
                    x = pg.evaluate("__dbg.me.pos.x")
                    z = pg.evaluate("__dbg.me.pos.z")
                    ppg.evaluate("([x,z])=>__dbg.me.pos.set(x,0,z)", [x + 1.6, z + 1.6])
                    ppg.wait_for_timeout(2500)
                    peer.update(ctx=ctx, pg=ppg)
                    print("[peer] %s at %s" % (vals[0], ppg.evaluate(
                        "__dbg.me.pos.toArray().map(v=>+v.toFixed(1))")), flush=True)
                elif nombre == "--peer-js":
                    if peer["pg"] is None:
                        raise SystemExit("--peer-js needs a --peer step before it")
                    print("[peer-js] %s = %s" % (vals[0][:90],
                                                peer["pg"].evaluate(vals[0])), flush=True)
                elif nombre == "--click":
                    x, y = float(vals[0]), float(vals[1])
                    pg.mouse.move(x, y)
                    pg.mouse.down()
                    pg.mouse.up()
                    pg.wait_for_timeout(400)
                    print("[click] %.0f %.0f -> %s" % (
                        x, y, pg.evaluate("__sel.estado() && __sel.estado().kind")), flush=True)
                elif nombre == "--shot":
                    ruta = os.path.join(args.out, vals[0] + ".png")
                    pg.screenshot(path=ruta)
                    print("[shot] " + ruta, flush=True)
                elif nombre == "--offline":
                    encendido = vals[0].lower() != "off"
                    pg.context.set_offline(encendido)
                    pg.wait_for_timeout(300)
                    print("[offline] %s (navigator.onLine=%s)" % (
                        "on" if encendido else "off",
                        pg.evaluate("navigator.onLine")), flush=True)
                elif nombre == "--reload":
                    pg.reload(wait_until="load")
                    boot(pg, quien)
                    print("[reload] back in the game (%d PUTs so far)" % cuenta[0], flush=True)
                elif nombre == "--net":
                    informe_red(red_net, vals[0], args.out)
                elif nombre == "--puts":
                    print("[puts] %d" % cuenta[0], flush=True)
                elif nombre == "--contrast":
                    fallos_contraste += medir_contraste(pg)

            if args.duel_close:
                try:
                    pg.evaluate("__dbg.duelo && __dbg.duelo.terminar && __dbg.duelo.terminar('huye')")
                except Exception:
                    pass
            if errores:
                print("[JS errors] " + " | ".join(errores[:3]), flush=True)
            if "--puts" in argv:
                print("[puts] total %d" % cuenta[0], flush=True)
            if peer["ctx"] is not None:
                peer["ctx"].close()
            b.close()
    finally:
        srv.terminate()
    if fallos_contraste:
        sys.exit("[probe] %d HUD texts below WCAG AA or not measurable" % fallos_contraste)


if __name__ == "__main__":
    main(sys.argv[1:])
