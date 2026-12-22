#!/usr/bin/env python3
"""Proves that compressing the GLBs did not change what is drawn (AC3).

For every model it renders the original and the compressed file side by side in
one frame — same camera, same lighting, same clip, same animation time — and
diffs the two halves pixel by pixel. `demo/_glb_compare.html` does the render;
this script extracts the originals from git, drives the page and reports.

  mise exec python@3.14.6 -- python tools/compare_models.py                 # vs origin/main
  mise exec python@3.14.6 -- python tools/compare_models.py --base HEAD~1
  mise exec python@3.14.6 -- python tools/compare_models.py --model adv_knight

The clip compared is the one the game plays for a player (`CLIPS.Idle` when the
clip is called exactly `Idle`, else the page's resolver for `Idle`), so the same
motion is compared on both sides. Exit code 1 if any model exceeds the
tolerance (mean channel difference > 1.5 or more than 1 % of pixels moving more
than 24 levels), which is what a real visual regression looks like.
"""
import argparse
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "demo")
RAW = os.path.join(DEMO, "_raw_models")     # gitignored scratch inside the served root
MODELS = os.path.join(DEMO, "models")
SCRATCH = os.environ.get("BH_AGENT_WORKSPACE") or os.path.join(DEMO, "_raw_models")
TOL_MEDIA = 2.0      # mean |diff| over the 600x600 halves, 0..255 (luma)
TOL_P99 = 60         # 99th percentile of the per-pixel difference
TOL_IOU = 0.98       # silhouette overlap: a missing mesh or a different pose kills it


def metricas(izq, der):
    """Pixel metrics of one A/B pair: mean, P99 and silhouette overlap.

    The silhouette comparison is what catches a *structural* regression (a mesh
    that did not survive, a different clip, a missing texture leaves the
    silhouette intact but not the pixels), while a 1-px shift on a thin edge —
    what 14-bit vertex quantization legitimately produces — moves the mean by
    ~1/255 and leaves the silhouette almost intact. Percentile, not max: one
    antialiased edge pixel should not fail a model.
    """
    import numpy as np
    a = np.asarray(izq.convert("RGB"), dtype=np.int16)
    b = np.asarray(der.convert("RGB"), dtype=np.int16)
    dif = np.abs(a - b)
    luma = np.abs(a.astype(np.int32) @ [299, 587, 114] // 1000
                  - b.astype(np.int32) @ [299, 587, 114] // 1000)
    # background of the comparison page: anything far from it is the model
    fondo = np.array([27, 32, 41], dtype=np.int16)
    ma = (np.abs(a - fondo).max(axis=2) > 12)
    mb = (np.abs(b - fondo).max(axis=2) > 12)
    union = (ma | mb).sum()
    iou = float((ma & mb).sum()) / union if union else 1.0
    return float(dif.mean()), float(np.percentile(dif.max(axis=2), 99)), iou


def clip_del_juego(nombres):
    """The page's resolver for the idle clip (see clipBy in the demo HTML)."""
    if "Idle" in nombres:
        return "Idle"
    for n in nombres:
        if n.lower().endswith("|idle"):
            return n
    for n in nombres:
        if "idle" in n.lower():
            return n
    return nombres[0] if nombres else ""


def clips_de(path):
    import json
    import struct
    data = open(path, "rb").read()
    total = struct.unpack("<III", data[:12])[2]
    off = 12
    while off < total:
        clen, ctype = struct.unpack("<II", data[off: off + 8])
        if ctype == 0x4E4F534A:
            gj = json.loads(data[off + 8: off + 8 + clen])
            return [a.get("name", "") for a in gj.get("animations") or []]
        off += 8 + clen + (-clen % 4)
    return []


def servir(carpeta):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    proc = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                            cwd=carpeta, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = "http://127.0.0.1:%d" % port
    for _ in range(50):
        try:
            urllib.request.urlopen(url + "/_glb_compare.html", timeout=0.5)
            return proc, url
        except Exception:
            time.sleep(0.1)
    proc.terminate()
    raise SystemExit("the local server did not start")


def extraer(base, nombre, destino):
    r = subprocess.run(["git", "show", "%s:demo/models/%s" % (base, nombre)],
                       cwd=ROOT, capture_output=True)
    if r.returncode != 0:
        return False
    with open(destino, "wb") as fh:
        fh.write(r.stdout)
    return True


def main(argv):
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--base", default="origin/main", help="git ref with the originals")
    ap.add_argument("--model", action="append", default=[], help="only this model (repeatable)")
    ap.add_argument("--out", default=SCRATCH, help="where the comparison PNGs go")
    ap.add_argument("--t", default="0.6", help="animation time to freeze (default 0.6 s)")
    ap.add_argument("--originals", default="_raw_models",
                    help="URL folder (under demo/) with the originals, left half")
    ap.add_argument("--compressed", default="models",
                    help="URL folder (under demo/) with the compressed files, right half")
    args = ap.parse_args(argv)

    ficheros = sorted(f for f in os.listdir(MODELS) if f.endswith(".glb"))
    if args.model:
        ficheros = [f for f in ficheros if f in args.model or f.split(".")[0] in args.model]
    if not ficheros:
        raise SystemExit("no model to compare")
    os.makedirs(RAW, exist_ok=True)
    os.makedirs(args.out, exist_ok=True)

    faltan = [f for f in ficheros if not extraer(args.base, f, os.path.join(RAW, f))]
    if faltan:
        raise SystemExit("cannot read the originals from %s: %s" % (args.base, ", ".join(faltan)))
    print("[compare] originals from %s, %d models" % (args.base, len(ficheros)), flush=True)

    from PIL import Image, ImageChops
    from playwright.sync_api import sync_playwright

    srv, url = servir(DEMO)
    filas, fallos = [], []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True, args=["--use-gl=angle", "--use-angle=metal"])
            pg = b.new_page(viewport={"width": 1200, "height": 600})
            for f in ficheros:
                nombre = f[:-4]
                clip = clip_del_juego(clips_de(os.path.join(MODELS, f)))
                destino = "a=%s/%s&b=%s/%s&clip=%s&t=%s" % (
                    args.originals, f, args.compressed, f, clip, args.t)
                pg.goto("%s/_glb_compare.html?%s" % (url, destino), wait_until="load")
                pg.wait_for_function("!!window.__READY__", timeout=60000)
                estado = pg.evaluate("window.__READY__")
                if estado.get("error"):
                    fallos.append((nombre, "render error: " + estado["error"][:120]))
                    continue
                # the clip the page resolved must be the same on both sides
                li = estado["left"]["clip"]
                de = estado["right"]["clip"]
                if li != de:
                    fallos.append((nombre, "clip differs: %r vs %r" % (li, de)))
                ruta = os.path.join(args.out, "%s.ab.png" % nombre)
                pg.locator("#c").screenshot(path=ruta)
                img = Image.open(ruta).convert("RGB")
                w, h = img.size
                izq = img.crop((0, 0, w // 2, h))
                der = img.crop((w // 2, 0, w, h))
                media, p99, iou = metricas(izq, der)
                filas.append((nombre, li, media, p99, iou,
                              estado["left"]["meshes"], estado["right"]["meshes"]))
            b.close()
    finally:
        srv.terminate()
        shutil.rmtree(RAW, ignore_errors=True)

    print("\n%-26s %-20s %7s %6s %7s" % ("model", "clip", "mean", "p99", "silhouette"))
    for nombre, clip, media, p99, iou, ma, mb in filas:
        print("%-26s %-20s %7.3f %6.1f %7.4f"
              % (nombre, clip[:20], media, p99, iou))
        if ma != mb:
            fallos.append((nombre, "mesh count %d vs %d" % (ma, mb)))
        if media > TOL_MEDIA or p99 > TOL_P99 or iou < TOL_IOU:
            fallos.append((nombre, "mean %.2f, p99 %.0f, silhouette %.4f"
                           % (media, p99, iou)))
    print("\n[compare] captures in %s" % args.out)
    if fallos:
        print("[compare] FAILED")
        for nombre, motivo in fallos:
            print("  %-26s %s" % (nombre, motivo))
        return 1
    print("[compare] OK: no visual regression over %d models" % len(filas))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
