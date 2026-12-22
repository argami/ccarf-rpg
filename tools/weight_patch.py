#!/usr/bin/env python3
"""Loads the compressed models and stops the world from loading itself twice.

Pairs with `tools/glb_optimize.py`, which leaves `demo/models/*.glb` meshopt-
compressed:

1. **Decoder.** Every GLB carries EXT_meshopt_compression, so GLTFLoader needs
   `MeshoptDecoder` (vendored with three, `addons/libs/meshopt_decoder.module.js`,
   24 KB, wasm inlined). Without `setMeshoptDecoder` the loader throws
   `setMeshoptDecoder must be called before loading compressed files`. The two
   places that build a loader — the module-level `loader` and the one inside
   `cargarModelo` — end up sharing the configured instance.

2. **Only the first zone loads up front.** The page used to call
   `gestionarZonas()` once at the end of the module, with the avatar still at
   the plaza — where every zone centre is 300 m away and `RADIO_CARGA` is 330,
   so **all five zones** (28 species, ~14 MB) were fetched while the gate was
   still up. The call goes away and the loop only manages zones once you are in
   the world, so the boot fetches the zone you wake up in; the rest loads as you
   walk towards it, exactly as before (the radius and the unload rule do not
   change, so nothing pops in later than it did).

Everything else is left alone: the monsters keep all four clips and the
`animations[0]` fallback the duel code relies on.
"""

ADD_IMPORT_OLD = "import { clone as skeletonClone } from 'three/addons/utils/SkeletonUtils.js';"
ADD_IMPORT_NEW = (ADD_IMPORT_OLD + "\n"
                  "import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';")

LOADER_OLD = "const loader = new GLTFLoader();"
LOADER_NEW = (LOADER_OLD + "\n"
              "// models are meshopt-compressed (tools/glb_optimize.py): the decoder is mandatory\n"
              "loader.setMeshoptDecoder(MeshoptDecoder);")

PEND_OLD = "MON_PEND[id] = new GLTFLoader().loadAsync(MON_SRC[id]).then(g=>{"
PEND_NEW = "MON_PEND[id] = loader.loadAsync(MON_SRC[id]).then(g=>{"

FRAME_OLD = "if(!SHOT && mundoListo) gestionarZonas();"
FRAME_NEW = ("if(!SHOT && mundoListo && jugando) gestionarZonas();"
             "   // nothing loads while the gate is up")

BOOT_OLD = "frame();\ngestionarZonas();"
BOOT_NEW = ("frame();\n"
            "// gestionarZonas() is NOT called here: with the avatar still at the plaza every\n"
            "// zone centre is inside RADIO_CARGA and the gate would download the whole map.\n"
            "// It runs from the first frame of entrarAlReino(), where the player already stands\n"
            "// in the zone they wake up in.")

ENTER_OLD = "if (!mundoListo) { construirMundo(); mundoListo = true; }"
ENTER_NEW = (ENTER_OLD + "\n"
             "  gestionarZonas();          // the zone you wake up in, and only that one")


def apply(html: str) -> str:
    out = html
    for viejo, nuevo, etiqueta in (
        (ADD_IMPORT_OLD, ADD_IMPORT_NEW, "meshopt import"),
        (LOADER_OLD, LOADER_NEW, "loader.setMeshoptDecoder"),
        (PEND_OLD, PEND_NEW, "cargarModelo shares the loader"),
        (FRAME_OLD, FRAME_NEW, "zone loop only while playing"),
        (BOOT_OLD, BOOT_NEW, "no eager gestionarZonas at boot"),
        (ENTER_OLD, ENTER_NEW, "first zone loaded on entry"),
    ):
        assert out.count(viejo) == 1, "weight: anchor '%s' (%s) appears %d times" % (
            viejo[:40], etiqueta, out.count(viejo))
        out = out.replace(viejo, nuevo, 1)
    return out
