#!/usr/bin/env python3
"""Weighs a GLB up and lists its clips — the measurement behind the compression.

  python tools/glb_stats.py                      # every model in demo/models
  python tools/glb_stats.py --clips adv_knight   # + the clip names, in file order
  python tools/glb_stats.py --ref origin/main    # the same for a committed version

Sizes are **logical**: an accessor costs `count * element size`, which is what it
occupies once decoded. On a meshopt-compressed file the bytes on disk are a
single opaque buffer, so `bufferView.byteLength` says nothing about what each
clip costs; the logical figure is the one that tells you whether the clips or
the meshes are the weight (they were: 76 clips, 1.3 MB of the knight's 3.66).

`--ref` reads the file out of git (`git show <ref>:demo/models/<name>`), which is
how the originals are compared after `tools/glb_optimize.py` has run in place.
"""
import argparse
import json
import os
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, "demo", "models")

# componentType -> bytes per element, type -> components
TAM = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
COMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}


def leer(path):
    """(json, bytes on disk) of a GLB."""
    data = open(path, "rb").read()
    magic, _ver, total = struct.unpack("<III", data[:12])
    if magic != 0x46546C67:
        raise SystemExit("%s is not a GLB" % path)
    off = 12
    while off < total:
        clen, ctype = struct.unpack("<II", data[off: off + 8])
        if ctype == 0x4E4F534A:
            return json.loads(data[off + 8: off + 8 + clen]), len(data)
        off += 8 + clen + (-clen % 4)
    raise SystemExit("%s has no JSON chunk" % path)


def bytes_de(gj, indices):
    """Logical bytes of a set of accessors (no double counting)."""
    n = 0
    for i in sorted(set(indices)):
        a = gj["accessors"][i]
        n += a["count"] * TAM.get(a["componentType"], 4) * COMP.get(a["type"], 1)
    return n


def informe(path, con_clips):
    gj, disco = leer(path)
    anims = gj.get("animations") or []
    accs_anim = []
    for an in anims:
        ids = []
        for s in an.get("samplers", []):
            ids += [s["input"], s["output"]]
        accs_anim.append((an.get("name", "?"), bytes_de(gj, ids)))
    accs_mesh = []
    for m in gj.get("meshes", []):
        for p in m.get("primitives", []):
            ids = list(p.get("attributes", {}).values())
            if "indices" in p:
                ids.append(p["indices"])
            accs_mesh.append(bytes_de(gj, ids))
    total_anim = sum(s for _n, s in accs_anim)
    total_mesh = sum(accs_mesh)
    comprimido = "EXT_meshopt_compression" in (gj.get("extensionsUsed") or [])
    print("%-26s disk=%7.2f MB  clips=%-3d anims=%6.2f MB  meshes=%6.2f MB%s"
          % (os.path.basename(path), disco / 1e6, len(anims), total_anim / 1e6,
             total_mesh / 1e6, "  (meshopt)" if comprimido else ""))
    if con_clips:
        for i, (n, s) in enumerate(accs_anim):
            print("    %2d %-34s %8.1f KB" % (i, n, s / 1024.0))
    return disco, total_anim, total_mesh, len(anims)


def main(argv):
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("modelos", nargs="*", help="model names or .glb paths")
    ap.add_argument("--clips", action="store_true", help="list the clips in file order")
    ap.add_argument("--ref", default=None, help="read the models from this git ref")
    args = ap.parse_args(argv)

    if args.modelos:
        rutas = []
        for f in args.modelos:
            ruta = f if os.path.sep in f else os.path.join(MODELS, f)
            if not ruta.endswith(".glb"):
                ruta += ".glb"
            if args.ref:      # always read that version, never what is on disk
                ruta = os.path.join(tempfile.mkdtemp(prefix="glbstats-"), os.path.basename(ruta))
                with open(ruta, "wb") as fh:
                    r = subprocess.run(["git", "show", "%s:demo/models/%s"
                                        % (args.ref, os.path.basename(ruta))],
                                       cwd=ROOT, capture_output=True)
                    if r.returncode != 0:
                        raise SystemExit("not in %s: %s" % (args.ref, f))
                    fh.write(r.stdout)
            rutas.append(ruta)
    else:
        rutas = [os.path.join(MODELS, f) for f in sorted(os.listdir(MODELS)) if f.endswith(".glb")]

    acumulado = [0, 0, 0]
    for ruta in rutas:
        disco, anim, malla, _n = informe(ruta, args.clips)
        acumulado[0] += disco
        acumulado[1] += anim
        acumulado[2] += malla
    if len(rutas) > 1:
        print("%-26s disk=%7.2f MB  clips=%-3s anims=%6.2f MB  meshes=%6.2f MB"
              % ("TOTAL (%d files)" % len(rutas), acumulado[0] / 1e6, "-",
                 acumulado[1] / 1e6, acumulado[2] / 1e6))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
