#!/usr/bin/env python3
"""Adelgaza los GLB de Ultimate Monsters: deja solo los clips que usa la arena.

Reconstruye el GLB conservando únicamente los accessors referenciados (mallas,
skin y las animaciones elegidas), así que también se lleva por delante el
peso muerto de las animaciones descartadas.

Uso: mise exec python@3.14.6 -- python tools/glb_prune.py
"""
import json
import os
import struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets/quaternius/um")
OUT = os.path.join(ROOT, "assets/quaternius/um_opt")
KEEP = ("idle", "walk", "death", "bite_front", "hitrecieve")


def read_glb(path):
    data = open(path, "rb").read()
    magic, ver, total = struct.unpack("<III", data[:12])
    assert magic == 0x46546C67
    off, chunks = 12, {}
    while off < total:
        clen, ctype = struct.unpack("<II", data[off: off + 8])
        chunks[ctype] = data[off + 8: off + 8 + clen]
        off += 8 + clen + (-clen % 4)
    return json.loads(chunks[0x4E4F534A]), chunks[0x004E4942]


def write_glb(path, gj, blob):
    jb = json.dumps(gj, separators=(",", ":")).encode()
    jb += b" " * (-len(jb) % 4)
    bb = bytes(blob) + b"\x00" * (-len(blob) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(jb) + 8 + len(bb)))
        f.write(struct.pack("<II", len(jb), 0x4E4F534A))
        f.write(jb)
        f.write(struct.pack("<II", len(bb), 0x004E4942))
        f.write(bb)


def prune(path, dst):
    gj, blob = read_glb(path)

    g = gj.get("extensionsUsed")
    # 1) animaciones que se quedan
    anims = [a for a in gj.get("animations", [])
             if any(k in (a.get("name") or "").lower() for k in KEEP)]
    if not anims:
        anims = gj.get("animations", [])[:1]
    gj["animations"] = anims

    # 2) accessors vivos
    used = set()
    for mesh in gj.get("meshes", []):
        for pr in mesh["primitives"]:
            used.update(v for k, v in pr.get("attributes", {}).items() if isinstance(v, int))
            if isinstance(pr.get("indices"), int):
                used.add(pr["indices"])
    for sk in gj.get("skins", []):
        if isinstance(sk.get("inverseBindMatrices"), int):
            used.add(sk["inverseBindMatrices"])
    for a in anims:
        for s in a["samplers"]:
            used.add(s["input"])
            used.add(s["output"])

    old_acc = gj["accessors"]
    new_acc, remap = [], {}
    new_blob = bytearray()
    views = []

    # 3) un bufferView por accessor, empaquetado
    for i in sorted(used):
        acc = dict(old_acc[i])
        bv = gj["bufferViews"][acc["bufferView"]]
        start = bv.get("byteOffset", 0)
        length = bv["byteLength"]
        # un accessor puede leer un trozo del view; se recorta si es posible
        stride = bv.get("byteStride")
        comp = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}[acc["componentType"]]
        ncomp = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[acc["type"]]
        elem = comp * ncomp
        need = acc["count"] * elem
        if stride and stride != elem:
            chunk = blob[start: start + acc["count"] * stride]
            dense = bytearray()
            for k in range(acc["count"]):
                dense += chunk[k * stride: k * stride + elem]
            chunk = bytes(dense)
            stride = elem
        else:
            off = acc.get("byteOffset", 0)
            chunk = blob[start + off: start + off + need]
            acc["byteOffset"] = 0
        while len(new_blob) % 4:
            new_blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(new_blob), "byteLength": len(chunk)})
        new_blob += chunk
        acc["bufferView"] = len(views) - 1
        remap[i] = len(new_acc)
        new_acc.append(acc)

    gj["accessors"] = new_acc
    gj["bufferViews"] = views
    gj["buffers"] = [{"byteLength": len(new_blob)}]

    for mesh in gj.get("meshes", []):
        for pr in mesh["primitives"]:
            pr["attributes"] = {k: remap[v] for k, v in pr.get("attributes", {}).items()}
            if isinstance(pr.get("indices"), int):
                pr["indices"] = remap[pr["indices"]]
            for tgt in pr.get("targets", []) or []:
                for k, v in list(tgt.items()):
                    tgt[k] = remap[v]
    for sk in gj.get("skins", []):
        if isinstance(sk.get("inverseBindMatrices"), int):
            sk["inverseBindMatrices"] = remap[sk["inverseBindMatrices"]]
    for a in gj["animations"]:
        for s in a["samplers"]:
            s["input"] = remap[s["input"]]
            s["output"] = remap[s["output"]]

    write_glb(dst, gj, new_blob)
    return len(anims)


def main():
    os.makedirs(OUT, exist_ok=True)
    total_in = total_out = 0
    for name in sorted(os.listdir(SRC)):
        if not name.endswith(".glb"):
            continue
        a = os.path.getsize(os.path.join(SRC, name))
        clips = prune(os.path.join(SRC, name), os.path.join(OUT, name))
        b = os.path.getsize(os.path.join(OUT, name))
        total_in += a
        total_out += b
    print(f"{total_in//1024} KB -> {total_out//1024} KB  ({100*total_out/total_in:.0f}%)")


if __name__ == "__main__":
    main()
