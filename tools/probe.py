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
  --peer-code CODE  seeds the peer's localStorage with that player code (the same
                    player in another browser: daily streak / save recovery)
  --sync URL        sends the game's worker traffic (RPGBASE) to that origin instead
                    of production; used with a local `wrangler dev` so the review
                    never touches the real D1 or writes real saves
  --puts            counts PUT requests to the sync worker from the start and prints
                    the running total on each --puts step (also one final line)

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
import urllib.error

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


def toque_cdp(pg):
    """Sends real touch events through CDP (Playwright's touchscreen only taps).

    The game reads Pointer Events, so the touch must be dispatched by the
    browser: a synthetic `TouchEvent` would never carry `pointerType: touch`.
    """
    cdp = pg.context.new_cdp_session(pg)

    def envia(tipo, x=0.0, y=0.0):
        puntos = [] if tipo == "touchEnd" else [{"x": float(x), "y": float(y), "id": 1}]
        cdp.send("Input.dispatchTouchEvent", {"type": tipo, "touchPoints": puntos})

    return envia


def caja_de(pg, sel):
    """Centre and size of the first element matching SEL, or None."""
    return pg.evaluate(
        "(s)=>{const e=document.querySelector(s); if(!e) return null;"
        "const r=e.getBoundingClientRect();"
        "if(!r.width || !r.height) return null;"
        "return {x:Math.round(r.left + r.width/2), y:Math.round(r.top + r.height/2),"
        " w:Math.round(r.width), h:Math.round(r.height)};}", sel)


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
    ap.add_argument("--peer-code", default=None, metavar="CODE",
                    help="seeds the peer's localStorage with that player code: the same "
                         "player opened in another browser (daily streak, save recovery)")
    ap.add_argument("--sync", default=None, metavar="URL",
                    help="sends RPGBASE traffic to URL instead of production: with a local "
                         "`wrangler dev`, the run never touches the real D1")
    ap.add_argument("--peer-js", action="append", default=[], metavar="EXPR",
                    help="evaluates an expression inside the peer page")
    ap.add_argument("--waitfor", action="append", nargs=2, default=[],
                    metavar=("EXPR", "SEGS"),
                    help="polls EXPR until it is truthy (or SEGS elapse) and prints "
                         "how long it took: the stopwatch for 'when did this happen'")
    ap.add_argument("--ev", action="store_true",
                    help="records POST /ev and answers 204 locally instead of sending it: "
                         "the funnel payload without writing Analytics Engine rows")
    ap.add_argument("--mobile", nargs="?", const="portrait", default=None,
                    choices=["portrait", "landscape"],
                    help="mobile emulation: 390x844 (portrait) or 844x390 (landscape), "
                         "touch screen, no keyboard; the page detects (pointer: coarse)")
    ap.add_argument("--stick", nargs=3, action="append", default=[],
                    metavar=("DX", "DY", "SEG"),
                    help="pushes the virtual stick DX,DY pixels from its centre and holds "
                         "it SEG seconds with a real touch: the only way to prove touch "
                         "movement without a keyboard")
    ap.add_argument("--tapsel", action="append", default=[], metavar="SEL",
                    help="taps the centre of a DOM element with a real touch (an action "
                         "button, an answer, the pad); prints the size of what it hit")
    ap.add_argument("--tdrag", nargs=4, action="append", default=[],
                    metavar=("X1", "Y1", "X2", "Y2"),
                    help="drags a real finger from X1,Y1 to X2,Y2 across the viewport: the "
                         "touch way of turning the camera")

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
        elif a in ("--js", "--shot", "--peer", "--peer-js"):
            cola.append((a, [argv[i + 1]])); i += 2
        elif a == "--waitfor":
            cola.append((a, argv[i + 1:i + 3])); i += 3
        elif a == "--stick":
            cola.append((a, argv[i + 1:i + 4])); i += 4
        elif a == "--tapsel":
            cola.append((a, [argv[i + 1]])); i += 2
        elif a == "--tdrag":
            cola.append((a, argv[i + 1:i + 5])); i += 5
        elif a == "--ev":
            cola.append((a, [])); i += 1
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
            # [P1#30] a phone is a different page: no keyboard, coarse pointer and
            # a viewport meta that is actually read (is_mobile). The touch steps
            # below only make sense here.
            vista = {"width": 1280, "height": 860}
            opciones = {}
            if args.mobile:
                vista = ({"width": 844, "height": 390} if args.mobile == "landscape"
                         else {"width": 390, "height": 844})
                opciones = {"is_mobile": True, "has_touch": True, "device_scale_factor": 3,
                            "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) "
                                          "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 "
                                          "Mobile/15E148 Safari/604.1"}
            pg = b.new_page(viewport=vista, **opciones)
            # [P1#36] the worker's traffic can be pointed at a local `wrangler dev`
            SYNC_ORIGEN = "https://ccarf-rpg-sync.ccarflashcards.workers.dev"
            if args.sync:
                destino = args.sync.rstrip("/")

                def al_worker(route):
                    """Forwards the call to the local worker. `continue_(url=...)` is
                    refused across protocols (https -> http), so the request is made
                    here and fulfilled: same bytes, same status, CORS included."""
                    req = route.request
                    url = destino + req.url[len(SYNC_ORIGEN):]
                    datos = None if req.method in ("GET", "HEAD") else req.post_data_buffer
                    cab = {k: v for k, v in req.headers.items()
                           if k.lower() not in ("host", "content-length", "connection")}
                    cab.setdefault("user-agent", "probe/1.0")
                    try:
                        pet = urllib.request.Request(url, data=datos, method=req.method, headers=cab)
                        try:
                            with urllib.request.urlopen(pet, timeout=20) as resp:
                                cuerpo, estado, cabeceras = resp.read(), resp.status, resp.headers.items()
                        except urllib.error.HTTPError as err:
                            cuerpo, estado, cabeceras = err.read(), err.code, err.headers.items()
                        fuera = {k: v for k, v in cabeceras
                                 if k.lower() not in ("content-encoding", "content-length",
                                                      "transfer-encoding", "connection")}
                        route.fulfill(status=estado, headers=fuera, body=cuerpo)
                    except Exception as e:
                        print("[sync] %s %s -> %s" % (req.method, url, e), flush=True)
                        route.fulfill(status=502, body="probe: local worker unreachable")

                pg.route(SYNC_ORIGEN + "/**", al_worker)
            if args.code:
                pg.add_init_script(
                    "localStorage.setItem('ccarf_rpg_sync_v1',"
                    "JSON.stringify({code:%r,rev:0,last:Date.now()}))" % args.code)
            errores = []
            peer = {"ctx": None, "pg": None}
            pg.on("pageerror", lambda e: errores.append(str(e)[:300]))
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
            toque = toque_cdp(pg) if (args.mobile or args.stick or args.tapsel) else None
            if args.mobile:
                print("[mobile] %s %dx%d touchpoints=%s coarse=%s tactil=%s" % (
                    args.mobile, vista["width"], vista["height"],
                    pg.evaluate("navigator.maxTouchPoints || 0"),
                    pg.evaluate("matchMedia('(pointer: coarse)').matches"),
                    pg.evaluate("!!(window.__tactil && __tactil.estado && __tactil.estado().activo)")),
                    flush=True)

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
                    if args.sync:
                        ppg.route(SYNC_ORIGEN + "/**", al_worker)
                    if args.peer_code:
                        ppg.add_init_script(
                            "localStorage.setItem('ccarf_rpg_sync_v1',"
                            "JSON.stringify({code:%r,rev:0,last:Date.now()}))" % args.peer_code)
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
                elif nombre == "--stick":
                    # [P1#30] the pad is analog and has no key: this is a real
                    # finger on it, held for SEG seconds, and the distance the
                    # character actually walked
                    if toque is None:
                        raise SystemExit("--stick needs --mobile (or a touch page)")
                    dx, dy, seg = float(vals[0]), float(vals[1]), float(vals[2])
                    centro = caja_de(pg, "#joy")
                    if not centro:
                        print("[stick] no #joy on this page: the touch controls are off "
                              "(?touch=0, or a build without them)", flush=True)
                        continue
                    antes = pg.evaluate("__dbg.me.pos.toArray().map(v=>+v.toFixed(2))")
                    toque("touchStart", centro["x"], centro["y"])
                    for k in range(1, 7):       # a finger does not teleport
                        toque("touchMove", centro["x"] + dx * k / 6.0,
                              centro["y"] + dy * k / 6.0)
                        pg.wait_for_timeout(16)
                    print("[stick] vector %s while held %.1f s" % (
                        pg.evaluate("[+__tactil.estado().x.toFixed(2),"
                                    "+__tactil.estado().y.toFixed(2),"
                                    "+__tactil.estado().mag.toFixed(2)]"), seg), flush=True)
                    pg.wait_for_timeout(int(seg * 1000))
                    toque("touchEnd")
                    pg.wait_for_timeout(200)
                    despues = pg.evaluate("__dbg.me.pos.toArray().map(v=>+v.toFixed(2))")
                    recorrido = ((despues[0] - antes[0]) ** 2 + (despues[2] - antes[2]) ** 2) ** 0.5
                    print("[stick] %.1f,%.1f -> %.1f,%.1f  walked %.1f m" % (
                        antes[0], antes[2], despues[0], despues[2], recorrido), flush=True)
                elif nombre == "--tapsel":
                    if toque is None:
                        raise SystemExit("--tapsel needs --mobile (or a touch page)")
                    # a selector may be computed in the page: js:"#dOpts .dopt:nth-child(" + (__dbg.duelo.D.preguntas[0].c+1) + ")"
                    sel = vals[0]
                    if sel.startswith("js:"):
                        sel = pg.evaluate(sel[3:])
                    caja = caja_de(pg, sel)
                    if not caja:
                        print("[tap] %s: not on screen" % sel, flush=True)
                        continue
                    toque("touchStart", caja["x"], caja["y"])
                    pg.wait_for_timeout(50)
                    toque("touchEnd")
                    pg.wait_for_timeout(450)
                    print("[tap] %s (%dx%d px) at %d,%d" % (
                        sel, caja["w"], caja["h"], caja["x"], caja["y"]), flush=True)
                elif nombre == "--tdrag":
                    # one finger across the scene: the camera must turn, which is the
                    # half of "can I play on a phone" a screenshot cannot prove
                    if toque is None:
                        raise SystemExit("--tdrag needs --mobile (or a touch page)")
                    x1, y1, x2, y2 = (float(v) for v in vals)
                    antes = pg.evaluate("[+__dbg.camYaw.toFixed(3), +__dbg.cam.position.y.toFixed(2)]")
                    toque("touchStart", x1, y1)
                    for k in range(1, 9):
                        toque("touchMove", x1 + (x2 - x1) * k / 8.0, y1 + (y2 - y1) * k / 8.0)
                        pg.wait_for_timeout(16)
                    toque("touchEnd")
                    pg.wait_for_timeout(250)
                    despues = pg.evaluate("[+__dbg.camYaw.toFixed(3), +__dbg.cam.position.y.toFixed(2)]")
                    print("[tdrag] yaw/pitch %s -> %s" % (antes, despues), flush=True)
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
