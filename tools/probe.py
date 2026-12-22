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
  --click X Y       clicks at screen coordinates (pointerdown + pointerup)
  --shot NAME       saves a capture to $SCRATCH/NAME.png (or to --out)
  --duel-close      closes the duel if one is open (so it does not cover the capture)
  --offline ON|OFF  toggles Chromium's offline mode mid-run (save-outbox tests)
  --reload          reloads the page and waits for the boot again (outbox flush)
  --peer ID         opens a second browser context (a second player) next to the
                    main one, for presence and PvP checks; --peer-js EXPR drives it
  --puts            counts PUT requests to the sync worker from the start and prints
                    the running total on each --puts step (also one final line)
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
                    help="prints the vencidos field of every GET/PUT /p/<code> seen")
    ap.add_argument("--peer", action="append", metavar="ID",
                    help="opens a second browser context (a second player) next to the "
                         "main one, for presence and PvP checks")
    ap.add_argument("--peer-js", action="append", default=[], metavar="EXPR",
                    help="evaluates an expression inside the peer page")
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
        elif a == "--offline":
            cola.append((a, [argv[i + 1]])); i += 2
        elif a in ("--reload", "--puts"):
            cola.append((a, [])); i += 1
        else:
            i += 1

    os.makedirs(args.out, exist_ok=True)
    from playwright.sync_api import sync_playwright

    srv, url = serve(args.source)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=not args.headed,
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
                            print("[put] code=%s rev=%s vencidos=%s" % (
                                req.url.rsplit("/p/", 1)[-1], body.get("rev"),
                                json.dumps(pay.get("vencidos"))), flush=True)
                    except Exception as e:
                        print("[put] unreadable: " + str(e)[:80], flush=True)

                def registrar_entrada(resp):
                    try:
                        req = resp.request
                        if req.method.upper() == "GET" and "/p/" in req.url and resp.status == 200:
                            body = json.loads(resp.text() or "{}")
                            pay = body.get("payload") or {}
                            print("[get] code=%s rev=%s vencidos=%s" % (
                                req.url.rsplit("/p/", 1)[-1], body.get("rev"),
                                json.dumps(pay.get("vencidos"))), flush=True)
                    except Exception:
                        pass

                pg.on("request", registrar_salida)
                pg.on("response", registrar_entrada)
            cuenta = [0]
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


if __name__ == "__main__":
    main(sys.argv[1:])
