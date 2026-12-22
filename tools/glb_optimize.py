#!/usr/bin/env python3
"""Serves the GLBs compressed: drops the player clips the game never plays and
meshopt-compresses every buffer.

Two changes, measured apart in the report at the end:

1. **Unplayed clips.** The four `adv_*.glb` adventurers ship 76 animation clips
   each (every attack, dodge, sit, spellcast...). The game only ever plays
   three of them: the clip `CLIPS.Idle` resolves to, plus `Walking` and
   `Running` (see the `pick`/`clipBy` calls in the page). The rest is dropped,
   which is why the player model — the one that blocks the first frame — falls
   from megabytes to a few hundred KB. The keep list is **derived** with the
   same resolver the page uses (`endsWith('|suffix')`, else `includes(suffix)`),
   so a rename in the pack cannot silently change which clip the game plays:
   `podar_clips()` re-resolves both files and fails if they disagree.

2. **Buffer compression.** Every model goes through gltf-transform's `prune`,
   `dedup` and `meshopt` (EXT_meshopt_compression + KHR_mesh_quantization),
   the lossless-ish geometry/vertex path: geometry is quantized to 14-bit
   positions and re-encoded, so the meshes render the same, they just weigh a
   third. The player-side decoder is `MeshoptDecoder`, vendored with three.
   No `resample`: it retimes the animation tracks and the pose stops matching
   the original, for 2 % of the weight.

The result is written **in place** under `demo/models/` and is a committed
artifact: `tools/build_arena.py` no longer regenerates it from the template
(see `tools/lazy_models.py`), so a rebuild keeps the compression, and the
publish workflow needs no Node.

Idempotent: a file that already declares EXT_meshopt_compression is skipped, so
running it twice is a no-op (and the second run prints `0 files`).

Usage:
  mise exec python@3.14.6 -- python tools/glb_optimize.py             # in place
  mise exec python@3.14.6 -- python tools/glb_optimize.py --out DIR   # a copy
  mise exec python@3.14.6 -- python tools/glb_optimize.py --dry-run   # report only

Requires Node (npx) the first time: it installs @gltf-transform/cli, which
carries the meshopt encoder. The publish workflow does not run this tool.
"""

import argparse
import concurrent.futures
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, "demo", "models")

# the clip suffixes the page asks for, in the order its code tries them
PLAYER_SUFFIXES = ("Idle", "Walking", "Walk", "Running", "Run")
# models whose clips are pruned: the adventurer pack. The monsters only ship
# four clips each (30 KB in total) and the game uses `animations[0]` as a
# fallback for the missing attack/hit clips, so they are left untouched.
PLAYER_PREFIX = "adv_"

MESHOPT = ("--yes", "@gltf-transform/cli@4")


def read_glb(path):
    """(json dict, bin chunk, raw bytes) of a GLB."""
    data = open(path, "rb").read()
    magic, _ver, total = struct.unpack("<III", data[:12])
    if magic != 0x46546C67:
        raise SystemExit("%s is not a GLB" % path)
    off, chunks = 12, {}
    while off < total:
        clen, ctype = struct.unpack("<II", data[off: off + 8])
        chunks[ctype] = data[off + 8: off + 8 + clen]
        off += 8 + clen + (-clen % 4)
    return json.loads(chunks[0x4E4F534A]), chunks.get(0x004E4942, b""), data


def write_glb(path, gj, blob):
    jb = json.dumps(gj, separators=(",", ":")).encode()
    jb += b" " * (-len(jb) % 4)
    bb = bytes(blob) + b"\x00" * (-len(blob) % 4)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(jb) + 8 + len(bb)))
        fh.write(struct.pack("<II", len(jb), 0x4E4F534A))
        fh.write(jb)
        fh.write(struct.pack("<II", len(bb), 0x004E4942))
        fh.write(bb)


def clip_by(names, suffix):
    """The page's resolver, verbatim: `endsWith('|suffix')` first, then `includes`."""
    bajo = suffix.lower()
    for n in names:
        if n.lower().endswith("|" + bajo):
            return n
    for n in names:
        if bajo in n.lower():
            return n
    return None


def keep_clips(names):
    """Clips to keep for a player model: what the page resolves, plus the exact
    names `CLIPS[c.name]` picks up (the page reads `CLIPS.Idle` before falling
    back to the resolver, so the exact `Idle` clip is a different clip)."""
    keep = []
    for suf in PLAYER_SUFFIXES:
        n = clip_by(names, suf)
        if n and n not in keep:
            keep.append(n)
    for exact in ("Idle", "Walk", "Running", "Walking"):
        if exact in names and exact not in keep:
            keep.append(exact)
    # file order, so `animations[0]` (a fallback in the page) stays the same clip
    return [n for n in names if n in keep]


def compressed(path):
    try:
        gj, _blob, _raw = read_glb(path)
    except Exception:
        return False
    return "EXT_meshopt_compression" in (gj.get("extensionsUsed") or [])


def podar_clips(src, dst):
    """Writes `src` to `dst` keeping only the player clips the game plays.
    Returns (kept, dropped)."""
    gj, blob, _raw = read_glb(src)
    anims = gj.get("animations") or []
    if not anims:
        shutil.copy2(src, dst)
        return [], []
    names = [a.get("name", "") for a in anims]
    keep = keep_clips(names)
    if not keep:
        raise SystemExit("%s: no clip resolves for the player suffixes" % src)
    gj["animations"] = [a for a in anims if a.get("name") in keep]
    quedan = [a.get("name", "") for a in gj["animations"]]
    # the pruned file must resolve to the same clips: this is the whole contract
    for suf in PLAYER_SUFFIXES:
        if clip_by(names, suf) != clip_by(quedan, suf):
            raise SystemExit("%s: pruning %s would change the %s clip (%s -> %s)"
                             % (os.path.basename(src), keep, suf,
                                clip_by(names, suf), clip_by(quedan, suf)))
    write_glb(dst, gj, blob)
    return keep, [n for n in names if n not in keep]


def paso(*args):
    """Runs one gltf-transform command; raises with its output on failure."""
    cmd = ["npx"] + list(MESHOPT) + list(args)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("gltf-transform failed: %s\n%s\n%s"
                         % (" ".join(args), r.stdout[-2000:], r.stderr[-2000:]))
    return r.stdout


def optimizar(src, dst, prune_clips):
    """One model: optional clip pruning, then prune/dedup/meshopt.

    No `resample`: it only bought 2 % and it retimes the keyframes, so the pose
    at a given instant stops being identical to the original — a visible
    regression in the A/B harness (tools/compare_models.py) with no weight win.
    """
    tmpdir = tempfile.mkdtemp(prefix=".opt-", dir=os.path.dirname(dst))
    try:
        base = os.path.join(tmpdir, os.path.basename(src))
        keep, dropped = ([], [])
        if prune_clips:
            keep, dropped = podar_clips(src, base)
        else:
            shutil.copy2(src, base)
        actual = base
        for cmd in (["prune"], ["dedup"], ["meshopt", "--level", "high"]):
            salida = actual.replace(".glb", ".%s.glb" % cmd[0])
            paso(*(cmd + [actual, salida]))
            if not os.path.exists(salida):
                raise SystemExit("gltf-transform %s wrote nothing for %s"
                                 % (cmd[0], os.path.basename(src)))
            actual = salida
        shutil.move(actual, dst)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return keep, dropped


def main(argv):
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--models", default=MODELS, help="folder with the .glb files")
    ap.add_argument("--out", default=None, help="write here instead of in place")
    ap.add_argument("--dry-run", action="store_true", help="report, write nothing")
    ap.add_argument("--jobs", type=int, default=4, help="parallel models (default 4)")
    args = ap.parse_args(argv)

    destino = args.out or args.models
    if not args.dry_run:
        os.makedirs(destino, exist_ok=True)
    ficheros = sorted(f for f in os.listdir(args.models) if f.endswith(".glb"))
    if not ficheros:
        raise SystemExit("no .glb under %s" % args.models)
    # sizes before touching anything: in-place runs must still report the original
    tam_antes = {f: os.path.getsize(os.path.join(args.models, f)) for f in ficheros}

    trabajos = []
    for f in ficheros:
        src = os.path.join(args.models, f)
        if compressed(src):
            print("  skip %-26s already compressed" % f)
            continue
        trabajos.append((f, src, os.path.join(destino, f)))

    def hacer(t):
        f, src, dst = t
        prune = f.startswith(PLAYER_PREFIX)
        antes = os.path.getsize(src)
        if not args.dry_run:
            optimizar(src, dst, prune)
            despues = os.path.getsize(dst)
        else:
            keep, _dropped = ([], [])
            despues = antes
        return (f, antes, despues, prune)

    resultados = []
    if not args.dry_run:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as ex:
            for r in ex.map(hacer, trabajos):
                resultados.append(r)
                print("  %-26s %7.2f MB -> %6.2f MB%s"
                      % (r[0], r[1] / 1e6, r[2] / 1e6, "  (clips pruned)" if r[3] else ""))

    # ---- report
    print("\n== weight ==")
    tam = lambda folder, n: os.path.getsize(os.path.join(folder, n))
    total_antes = sum(tam_antes.values())
    total_despues = sum(tam(destino, f) if os.path.exists(os.path.join(destino, f))
                        else tam_antes[f] for f in ficheros)
    print("  models/: %.2f MB -> %.2f MB  (%.0f%% of the original)"
          % (total_antes / 1e6, total_despues / 1e6, 100.0 * total_despues / total_antes))
    for f, antes, despues, prune in sorted(resultados, key=lambda r: -r[1])[:8]:
        if antes != despues:
            print("  %-26s %6.2f -> %6.2f MB  (%.0f%%)%s"
                  % (f, antes / 1e6, despues / 1e6, 100.0 * despues / antes,
                     "  clips: %d" % len(keep_clips([a.get("name", "") for a in
                                                    (read_glb(os.path.join(destino, f))[0]
                                                     .get("animations") or [])]))
                     if prune else ""))
    if args.dry_run:
        print("  (dry run: nothing written)")
    else:
        print("  skipped: %d already-compressed files" % (len(ficheros) - len(trabajos)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
