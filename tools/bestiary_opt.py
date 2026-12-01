#!/usr/bin/env python3
"""Optimiza los GLB del Bestiary y genera variantes de color por dominio.

- Reduce texturas: baseColor -> JPEG 1024, normal/ORM -> PNG 512, emissive -> JPEG 256.
- Sustituye el baseColor por las variantes _1/_2/_3 del pack.
- Reconstruye el GLB (chunks JSON + BIN) para no arrastrar los bufferViews viejos.

Uso:  mise exec python@3.14.6 -- python tools/bestiary_opt.py
Salida: assets/quaternius/opt/<modelo>_v<n>.glb
"""
import io
import json
import math
import os
import struct

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(
    ROOT,
    "assets/quaternius/bestiary/Bestiary - Dungeon Monsters Kit[Standard]",
)
OUT = os.path.join(ROOT, "assets/quaternius/opt")

# tamaño objetivo por tipo de mapa
LIMITS = {
    "basecolor": (1024, "JPEG"),
    "normal": None,      # se descarta: estilo plano, no compensa el peso
    "orm": (128, "PNG"),
    "emissive": None,    # se descarta: los ojos ya brillan con el emisivo plano
}


def read_glb(path):
    data = open(path, "rb").read()
    magic, version, total = struct.unpack("<III", data[:12])
    assert magic == 0x46546C67, "no es un GLB"
    off, chunks = 12, {}
    while off < total:
        clen, ctype = struct.unpack("<II", data[off : off + 8])
        chunks[ctype] = data[off + 8 : off + 8 + clen]
        off += 8 + clen + (-clen % 4)
    return json.loads(chunks[0x4E4F534A]), chunks[0x004E4942]


def write_glb(path, gj, bin_data):
    jb = json.dumps(gj, separators=(",", ":")).encode()
    jb += b" " * (-len(jb) % 4)
    bb = bin_data + b"\x00" * (-len(bin_data) % 4)
    total = 12 + 8 + len(jb) + 8 + len(bb)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(jb), 0x4E4F534A))
        f.write(jb)
        f.write(struct.pack("<II", len(bb), 0x004E4942))
        f.write(bb)


def classify(name):
    n = (name or "").lower()
    if "basecolor" in n:
        return "basecolor"
    if "normal" in n:
        return "normal"
    if "orm" in n:
        return "orm"
    if "emissive" in n:
        return "emissive"
    return "orm"


def drop_texture(gj, kind):
    """Quita del material las referencias a una textura descartada."""
    m = gj["materials"][0]
    if kind == "normal":
        m.pop("normalTexture", None)
    elif kind == "emissive":
        m.pop("emissiveTexture", None)
        m.pop("emissiveFactor", None)
        m.get("extensions", {}).pop("KHR_materials_emissive_strength", None)


FLAT = {"normal": (128, 128, 255), "emissive": (0, 0, 0)}


def optimize_image(raw, kind):
    spec = LIMITS[kind]
    if spec is None:
        # píxel plano: mantiene el índice de textura válido y no pesa nada
        im = Image.new("RGBA", (2, 2), FLAT[kind] + (255,))
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True)
        return buf.getvalue(), "image/png"
    size, fmt = spec
    im = Image.open(io.BytesIO(raw))
    im = im.convert("RGBA" if fmt == "PNG" else "RGB")
    if max(im.size) > size:
        im.thumbnail((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    if fmt == "JPEG":
        im.save(buf, "JPEG", quality=86, optimize=True, progressive=True)
        mime = "image/jpeg"
    else:
        im.save(buf, "PNG", optimize=True)
        mime = "image/png"
    return buf.getvalue(), mime


def build(model, variant=None, texdir=None):
    """Devuelve (glb_bytes, stats). variant None = baseColor original del GLB."""
    gj, binc = read_glb(os.path.join(SRC, "Exports/GLB (Godot-Unreal)", f"{model}.glb"))
    img_views = {im["bufferView"] for im in gj.get("images", [])}
    keep = [i for i, bv in enumerate(gj["bufferViews"]) if i not in img_views]

    new_bin = bytearray()
    views = []
    for i in keep:
        bv = gj["bufferViews"][i]
        start = bv.get("byteOffset", 0)
        chunk = binc[start : start + bv["byteLength"]]
        while len(new_bin) % 4:
            new_bin.append(0)
        nb = dict(bv)
        nb["byteOffset"] = len(new_bin)
        nb.pop("byteStride", None) if bv.get("byteStride") == 0 else None
        views.append(nb)
        new_bin += chunk

    remap = {old: new for new, old in enumerate(keep)}
    for acc in gj.get("accessors", []):
        if "bufferView" in acc:
            acc["bufferView"] = remap[acc["bufferView"]]

    stats = []
    for im in gj.get("images", []):
        kind = classify(im.get("name"))
        raw = binc[gj["bufferViews"][im["bufferView"]].get("byteOffset", 0):]
        bv = gj["bufferViews"][im["bufferView"]]
        raw = binc[bv.get("byteOffset", 0): bv.get("byteOffset", 0) + bv["byteLength"]]
        if kind == "basecolor" and variant and texdir:
            alt = os.path.join(texdir, f"T_{model}_BaseColor_{variant}.png")
            if os.path.exists(alt):
                raw = open(alt, "rb").read()
        data, mime = optimize_image(raw, kind)
        while len(new_bin) % 4:
            new_bin.append(0)
        views.append({"buffer": 0, "byteOffset": len(new_bin), "byteLength": len(data)})
        new_bin += data
        im["bufferView"] = len(views) - 1
        im["mimeType"] = mime
        stats.append((im.get("name"), kind, len(data) // 1024))

    gj["bufferViews"] = views
    gj["buffers"] = [{"byteLength": len(new_bin)}]
    out = os.path.join(OUT, f"{model.lower()}_v{variant or 0}.glb")
    write_glb(out, gj, bytes(new_bin))
    return out, stats


def main():
    os.makedirs(OUT, exist_ok=True)
    texdir = os.path.join(SRC, "Textures")
    for model in ("Imp", "Puglin"):
        for v in (1, 2, 3):
            path, stats = build(model, v, texdir)
            print(f"{os.path.basename(path):16} {os.path.getsize(path)//1024:5} KB  {stats}")


if __name__ == "__main__":
    main()
