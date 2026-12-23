#!/usr/bin/env python3
"""Gate del manifest instalable ([P1#33]): manifest, iconos y "instalar".

Se ejecuta **después** de `tools/build_arena.py` y `tools/make_site.py`, sobre
lo construido (`site/` por defecto, `demo/` con `--root demo`). Comprueba, en
este orden:

  1. `manifest.webmanifest` es JSON válido y lleva lo que Chromium exige para
     ofrecer "instalar": nombre, `start_url` explícita, `display`, colores y
     un icono de 192, otro de 512 y uno `maskable`.
  2. cada icono del manifest existe, es un PNG y mide de verdad lo que declara
     (se lee la cabecera IHDR, no se fía del nombre del fichero).
  3. la landing bilingüe (`index.html`) y el juego (`game.html`) enlazan el
     manifest y el `apple-touch-icon`, y los dos enlaces resuelven a ficheros
     reales.
  4. servido por HTTP, todo eso contesta 200: ni un 404 de manifest ni de icono.
  5. **no hay service worker**: ni `serviceWorker.register` en las dos páginas
     ni un `sw.js` publicado. [P1#33] permite como mucho caché trivial y esta
     tarjeta no añade ninguna: nada de un SW gestionando actualizaciones.

Uso: mise exec python@3.14.6 -- python tools/check_pwa.py [--root site|demo]

Sale con código 1 si algo falla, así que vale como puerta en CI.
"""

import argparse
import json
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# qué páginas lleva cada raíz servida: site/ es lo publicado, demo/ es el banco
# de pruebas (su página es ccarf-arena-demo.html y no tiene landing)
ROOTS = {
    "site": ("index.html", "game.html"),
    "demo": ("ccarf-arena-demo.html",),
}

DISPLAY_OK = ("standalone", "minimal-ui", "fullscreen", "window-controls-overlay")
RE_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
RE_LINK = re.compile(r"<link\b[^>]*>", re.I)
RE_META = re.compile(r"<meta\b[^>]*>", re.I)
RE_ATTR = re.compile(r'([\w:-]+)\s*=\s*("([^"]*)"|\'([^\']*)\'|([^\s>]+))')


def attrs(tag):
    out = {}
    for m in RE_ATTR.finditer(tag):
        out[m.group(1).lower()] = m.group(3) or m.group(4) or m.group(5) or ""
    return out


def png_size(path):
    """(ancho, alto) de un PNG leídos de su IHDR; None si no es un PNG."""
    with open(path, "rb") as fh:
        cab = fh.read(24)
    if len(cab) < 24 or cab[:8] != b"\x89PNG\r\n\x1a\n" or cab[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", cab[16:24])


def check_manifest(root, fallos):
    ruta = os.path.join(root, "manifest.webmanifest")
    if not os.path.isfile(ruta):
        fallos.append("falta %s" % os.path.relpath(ruta, ROOT))
        return None
    try:
        man = json.load(open(ruta, encoding="utf-8"))
    except ValueError as e:
        fallos.append("manifest.webmanifest no es JSON válido: %s" % e)
        return None

    # Chromium no ofrece instalar sin estos campos
    for campo in ("name", "short_name", "start_url", "display", "theme_color", "background_color"):
        if not str(man.get(campo) or "").strip():
            fallos.append("manifest: falta %r" % campo)
    if man.get("start_url") and "." not in str(man["start_url"]):
        fallos.append("manifest: start_url %r no apunta a una página" % man["start_url"])
    if man.get("display") not in DISPLAY_OK:
        fallos.append("manifest: display %r no es instalable (%s)"
                      % (man.get("display"), "/".join(DISPLAY_OK)))
    for campo in ("theme_color", "background_color"):
        if man.get(campo) and not RE_HEX.match(str(man[campo])):
            fallos.append("manifest: %s %r no es #rrggbb" % (campo, man[campo]))
    if man.get("prefer_related_applications") is True:
        fallos.append("manifest: prefer_related_applications=true bloquea la instalación")

    iconos = man.get("icons") or []
    if not iconos:
        fallos.append("manifest: no declara ningún icono")
    vistos = {"192x192": False, "512x512": False}
    tiene_maskable = False
    for ic in iconos:
        src = str(ic.get("src") or "")
        if not src:
            fallos.append("manifest: un icono sin src")
            continue
        destino = os.path.normpath(os.path.join(root, src.split("?")[0].lstrip("/")))
        if not os.path.isfile(destino):
            fallos.append("manifest: el icono %s no existe (%s)" % (src, destino))
            continue
        tamaño = png_size(destino)
        declarado = str(ic.get("sizes") or "")
        if tamaño is None:
            fallos.append("manifest: %s no es un PNG" % src)
            continue
        if "%dx%d" % tamaño != declarado:
            fallos.append("manifest: %s declara %s y mide %dx%d"
                          % (src, declarado, tamaño[0], tamaño[1]))
        vistos[declarado] = True
        if "maskable" in str(ic.get("purpose") or ""):
            tiene_maskable = True
    for tamaño, hay in vistos.items():
        if not hay:
            fallos.append("manifest: falta un icono %s (Chromium lo exige)" % tamaño)
    if not tiene_maskable:
        fallos.append("manifest: falta un icono \"purpose\": \"maskable\" (Android lo recorta)")
    return man


def check_page(root, pagina, fallos):
    ruta = os.path.join(root, pagina)
    if not os.path.isfile(ruta):
        fallos.append("falta %s" % os.path.relpath(ruta, ROOT))
        return {}
    html = open(ruta, encoding="utf-8").read()
    enlaces = {}

    for etiqueta in RE_LINK.findall(html):
        a = attrs(etiqueta)
        rel = (a.get("rel") or "").lower().split()
        if "manifest" in rel:
            enlaces["manifest"] = a.get("href") or ""
        if "apple-touch-icon" in rel:
            enlaces["apple-touch-icon"] = a.get("href") or ""

    if not enlaces.get("manifest"):
        fallos.append("%s: no enlaza el manifest" % pagina)
    if not enlaces.get("apple-touch-icon"):
        fallos.append("%s: no enlaza un apple-touch-icon" % pagina)

    tema = [attrs(t).get("content") for t in RE_META.findall(html)
            if (attrs(t).get("name") or "").lower() == "theme-color"]
    if not tema or not tema[0]:
        fallos.append("%s: no declara theme-color" % pagina)

    for clave, href in enlaces.items():
        if not href:
            continue
        if href.startswith("data:") or "://" in href:
            fallos.append("%s: %s con URL absoluta (%s)" % (pagina, clave, href[:40]))
            continue
        destino = os.path.normpath(os.path.join(root, href.split("?")[0].lstrip("/")))
        if not os.path.isfile(destino):
            fallos.append("%s: %s -> %s no existe" % (pagina, clave, href))
        elif destino.endswith(".webmanifest"):
            enlaces["manifest"] = href

    # [P1#33] no queremos un service worker, ni siquiera uno "trivial"
    if "serviceWorker" in html or "serviceworker" in html.lower():
        fallos.append("%s: registra un service worker (esta tarjeta no debe traer ninguno)"
                     % pagina)
    return enlaces


def check_sw(root, fallos):
    for dp, dirs, fs in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "vendor")]
        for f in fs:
            if f in ("sw.js", "service-worker.js") or f.endswith(".sw.js"):
                fallos.append("hay un service worker publicado: %s"
                              % os.path.relpath(os.path.join(dp, f), root))


def check_http(root, paginas, enlaces, fallos):
    """Sirve root/ y pide las URLs que las páginas y el manifest declaran."""
    class Silencioso(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass                     # el gate habla por sus hallazgos, no por el log

    pedir = list(paginas)
    for href in enlaces.values():
        if href and not href.startswith("data:") and "://" not in href:
            pedir.append(href.lstrip("./"))

    servidor = ThreadingHTTPServer(
        ("127.0.0.1", 0), lambda *a, **k: Silencioso(*a, directory=root, **k))
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    base = "http://127.0.0.1:%d/" % servidor.server_address[1]
    try:
        man = None
        for rel in pedir:
            url = base + rel
            try:
                with urllib.request.urlopen(url, timeout=5) as resp:
                    cuerpo, codigo = resp.read(), resp.status
            except urllib.error.HTTPError as e:
                fallos.append("HTTP %d en %s (404 = enlace roto)" % (e.code, rel))
                continue
            except Exception as e:                     # servidor caído, timeout
                fallos.append("no se pudo pedir %s: %s" % (rel, e))
                continue
            if codigo != 200:
                fallos.append("HTTP %d en %s" % (codigo, rel))
            if rel.endswith(".webmanifest"):
                try:
                    man = json.loads(cuerpo.decode("utf-8"))
                except ValueError as e:
                    fallos.append("el manifest servido no es JSON: %s" % e)
        if man:
            for ic in man.get("icons") or []:
                src = str(ic.get("src") or "")
                if not src:
                    continue
                try:
                    with urllib.request.urlopen(base + src.lstrip("./"), timeout=5) as resp:
                        if resp.status != 200:
                            fallos.append("HTTP %d en el icono %s" % (resp.status, src))
                        resp.read()
                except urllib.error.HTTPError as e:
                    fallos.append("HTTP %d en el icono %s" % (e.code, src))
                except Exception as e:
                    fallos.append("no se pudo pedir el icono %s: %s" % (src, e))
    finally:
        servidor.shutdown()
        servidor.server_close()
        hilo.join(timeout=5)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default="site", choices=("site", "demo"),
                    help="qué raíz construida se comprueba (site por defecto)")
    args = ap.parse_args(argv)

    root = os.path.join(ROOT, args.root)
    if not os.path.isdir(root):
        sys.exit("%s no existe — construye antes con tools/build_arena.py y tools/make_site.py"
                 % os.path.relpath(root, ROOT))

    paginas = ROOTS[args.root]
    fallos, enlaces = [], {}
    check_manifest(root, fallos)
    for pagina in paginas:
        enlaces.update(check_page(root, pagina, fallos))
    check_sw(root, fallos)
    check_http(root, paginas, enlaces, fallos)

    if fallos:
        print("PWA: %d problema(s) en %s" % (len(fallos), os.path.relpath(root, ROOT)))
        for f in fallos:
            print("  - " + f)
        return 1
    print("PWA OK (%s): manifest válido, iconos 192/512 + maskable, %s enlazados, "
          "sin service worker" % (os.path.relpath(root, ROOT), " y ".join(paginas)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
