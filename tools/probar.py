#!/usr/bin/env python3
"""Banco de pruebas del juego: un solo script para todo.

Levanta un servidor local, abre el juego en Chromium, crea un personaje y
ejecuta los pasos que le pases, en orden. Los pasos se repiten cuantas veces
quieras y se ejecutan de izquierda a derecha.

  --tp X Z          teletransporta al jugador (espera 1,5 s a que cargue la zona)
  --look YAW        orienta la cámara (radianes; 0 mira a -Z)
  --js "EXPR"       evalúa una expresión JS dentro de la página e imprime el resultado
  --walk W SEG      mantiene la tecla W pulsada SEG segundos
  --wait SEG        espera
  --click X Y       clic en coordenadas de pantalla (pointerdown + pointerup)
  --shot NOMBRE     guarda una captura en $SCRATCH/NOMBRE.png (o en --out)
  --duel-close      cierra el duelo si hay uno abierto (para que no tape la captura)

Ejemplos:
  # una sola pregunta
  mise exec python@3.14.6 -- python tools/probar.py --js "__dbg.me.pos.toArray()"

  # cruzar el puente y fotografiarlo
  mise exec python@3.14.6 -- python tools/probar.py \
      --tp -123 -145 --look 0.94 --js "__dbg.mundo.suelo(-123,-145)" \
      --walk w 4 --shot puente

  # ¿hay algo bloqueando en un punto?
  mise exec python@3.14.6 -- python tools/probar.py \
      --js "__dbg.cols.filter(c=>Math.hypot(c.x+123.6,c.z+144.9)<3).length"

Opciones de arranque:
  --source demo|site   qué HTML sirve (por defecto demo, el recién construido)
  --player ID          fuerza otro identificador (por defecto, el de .probe-id)
  --out DIR            carpeta de las capturas (por defecto el scratch de Hermes)
  --headed             abre la ventana en vez de headless
  --timeout SEG        límite global (por defecto 180)
"""

import argparse
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = {
    "demo": (os.path.join(ROOT, "demo"), "ccarf-arena-demo.html"),
    "site": (os.path.join(ROOT, "site"), "juego.html"),
}
SCRATCH = os.environ.get("BH_AGENT_WORKSPACE") or os.path.join(tempfile.gettempdir(), "probar-ccarf")
ID_FILE = os.path.join(ROOT, ".probe-id")


def probe_id(force=None):
    """Un solo identificador para todas las pruebas: se genera la primera vez y
    se reutiliza siempre, para no dejar nombres huérfanos en partidas y presencia."""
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
    """Servidor estático en un puerto libre; devuelve (proceso, url)."""
    folder, page = SRC[source]
    if not os.path.exists(os.path.join(folder, page)):
        sys.exit("no existe %s/%s — construye antes con tools/build_arena.py" % (folder, page))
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
    sys.exit("el servidor local no arrancó")


def boot(pg, player, timeout_ms=45000):
    """Espera a que acabe la pantalla de carga: o ya está en el reino (partida
    recuperada del localStorage) o aparece el portal para crear personaje."""
    pg.wait_for_function(
        "(()=>{const l=document.getElementById('load');"
        "return !l || l.classList.contains('off');})()", timeout=timeout_ms)
    if pg.evaluate("!!(window.__sel && __sel.estado2 && __sel.estado2().jugando)"):
        print("[boot] partida recuperada del navegador", flush=True)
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
    pg.wait_for_timeout(4000)                      # modelos y primera zona
    for sel in ("#ccClose", "#close", "#ok"):     # cierra el modal del código
        try:
            pg.eval_on_selector(sel, "e=>e.click()")
        except Exception:
            pass
    pg.wait_for_timeout(800)


def main(argv):
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--source", default="demo", choices=sorted(SRC))
    ap.add_argument("--player", default=None, help="por defecto, el único identificador de pruebas")
    ap.add_argument("--out", default=SCRATCH)
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--timeout", type=float, default=180)
    ap.add_argument("--tp", nargs=2, action="append", metavar=("X", "Z"))
    ap.add_argument("--look", type=float, action="append")
    ap.add_argument("--js", action="append", default=[])
    ap.add_argument("--walk", nargs=2, action="append", metavar=("TECLA", "SEG"))
    ap.add_argument("--wait", type=float, action="append")
    ap.add_argument("--click", nargs=2, action="append", metavar=("X", "Y"))
    ap.add_argument("--shot", action="append", default=[])
    ap.add_argument("--duel-close", action="store_true")
    ap.add_argument("--shot-boot", default=None, metavar="NOMBRE",
                    help="captura la pantalla de carga antes de entrar")
    ap.add_argument("--code", default=None, metavar="CODIGO",
                    help="siembra un código en localStorage antes de cargar "
                         "(prueba el camino 'ya tengo partida')")

    # los pasos se ejecutan en el orden en que aparecen en la línea de órdenes:
    # argparse los agruparía por tipo, así que la secuencia se lee de argv
    args = ap.parse_args(argv)
    i, cola = 0, []
    while i < len(argv):
        a = argv[i]
        if a in ("--tp", "--walk", "--click"):
            cola.append((a, argv[i + 1:i + 3])); i += 3
        elif a in ("--look", "--wait"):
            cola.append((a, [argv[i + 1]])); i += 2
        elif a in ("--js", "--shot"):
            cola.append((a, [argv[i + 1]])); i += 2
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
            pg.on("pageerror", lambda e: errores.append(str(e)[:300]))
            t0 = time.time()
            # con --shot-boot no se espera al evento load: el módulo usa
            # top-level await y el load llega cuando ya se ve el portal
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
                    print("[probar] límite de %.0f s alcanzado" % args.timeout, flush=True)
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

            if args.duel_close:
                try:
                    pg.evaluate("__dbg.duelo && __dbg.duelo.terminar && __dbg.duelo.terminar('huye')")
                except Exception:
                    pass
            if errores:
                print("[errores JS] " + " | ".join(errores[:3]), flush=True)
            b.close()
    finally:
        srv.terminate()


if __name__ == "__main__":
    main(sys.argv[1:])
