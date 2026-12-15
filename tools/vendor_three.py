#!/usr/bin/env python3
"""Vendor the pinned three.js release into the serving roots.

Source of truth: assets/vendor/three/<release>/, mirroring the unpkg layout
(build/three.module.js, examples/jsm/<loader|utils>/...). The serving roots
(site/ for Pages, demo/ for local probes) get the layout the game's import
map points at: the module at the root of vendor/three/ and the addons under
vendor/three/addons/<group>/<file>.js, which is what GLTFLoader's relative
import of ../utils/BufferGeometryUtils.js expects.

The import map cannot carry subresource integrity, so SHA256SUMS.txt goes
through verify() at build time, before any copy lands anywhere.
"""

import hashlib
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR = os.path.join(ROOT, "assets", "vendor", "three")


def pin():
    """Directory of the one pinned release under assets/vendor/three/."""
    releases = sorted(d for d in os.listdir(VENDOR)
                      if os.path.isdir(os.path.join(VENDOR, d)))
    if len(releases) != 1:
        raise SystemExit(
            "assets/vendor/three/ must hold exactly one pinned release, found: %s"
            % (", ".join(releases) or "none"))
    return os.path.join(VENDOR, releases[0])


def verify(src):
    """Check every file listed in SHA256SUMS.txt against its recorded hash."""
    sums = read_manifest(src)
    for rel in sorted(sums):
        try:
            with open(os.path.join(src, rel), "rb") as fh:
                got = hashlib.sha256(fh.read()).hexdigest()
        except OSError as exc:
            raise SystemExit("vendor file unreadable: %s (%s)" % (rel, exc))
        if got != sums[rel]:
            raise SystemExit("vendor integrity failed: %s (wanted %s, got %s)"
                             % (rel, sums[rel], got))


def read_manifest(src):
    """Parse SHA256SUMS.txt into {relative path: hash}."""
    path = os.path.join(src, "SHA256SUMS.txt")
    sums = {}
    for line in open(path, encoding="utf-8"):
        parts = line.strip().split(None, 1)
        if not parts:
            continue
        if len(parts) != 2:
            raise SystemExit("malformed line in %s: %s" % (path, line.strip()))
        sums[parts[1].strip().lstrip("*")] = parts[0]
    return sums


def _root_layout(rel):
    """Source-tree path -> serving-root path (build/ X -> X, examples/jsm/ X -> addons/ X)."""
    if rel.startswith("build/"):
        return rel[len("build/"):]
    if rel.startswith("examples/jsm/"):
        return "addons/" + rel[len("examples/jsm/"):]
    return os.path.basename(rel)


def publish(dest):
    """Verify, then copy the pinned release into dest. Returns the file count."""
    src = pin()
    verify(src)
    sums = read_manifest(src)
    pairs = []
    for dp, _dirs, fs in os.walk(src):
        for f in fs:
            rel = os.path.relpath(os.path.join(dp, f), src)
            if rel == "SHA256SUMS.txt":
                continue   # regenerated below with serving-layout paths
            if rel not in sums:
                raise SystemExit("vendor file not in SHA256SUMS.txt: %s" % rel)
            pairs.append((rel, _root_layout(rel)))
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest, exist_ok=True)
    for rel, target in pairs:
        dst = os.path.join(dest, target)
        os.makedirs(os.path.dirname(dst) or dest, exist_ok=True)
        shutil.copy2(os.path.join(src, rel), dst)
    # same hashes under serving-layout paths, so `shasum -a 256 -c` works in place
    with open(os.path.join(dest, "SHA256SUMS.txt"), "w", encoding="utf-8") as out:
        for rel, target in sorted(pairs, key=lambda p: p[1]):
            out.write("%s  %s\n" % (sums[rel], target))
    n = 0
    for _dp, _dirs, fs in os.walk(dest):
        n += len(fs)
    return n
