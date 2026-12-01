#!/usr/bin/env python3
"""Cambia el muñeco astronauta por los esqueletos de KayKit (ambiente de fantasía).

El avatar humanoide venía de un GLB incrustado en base64 con rig Mixamo y pinta
de astronauta. Aquí se sirve `models/kk_warrior.glb` (KayKit Character Pack),
se normaliza su altura a 1,72 m y se deja que las animaciones caigan en
Idle / Walking_A / Running_A por el `includes()` de clipBy.
"""

DATA_OLD = "const DATA = 'models/player.glb';"
DATA_NEW = "const DATA = 'models/kk_warrior.glb';"

SCALE_OLD = "  const root = skeletonClone(gltf.scene);"
SCALE_NEW = """  const root = skeletonClone(gltf.scene);
  {  // los packs de KayKit vienen a otra escala: se fija la altura real
    root.updateMatrixWorld(true);
    const bb = new THREE.Box3().setFromObject(root);
    const talla = bb.max.y - bb.min.y;
    if (isFinite(talla) && talla > .01) {
      root.userData.escalaBase = 1.72 / talla;
      root.scale.setScalar(root.userData.escalaBase);
    }
  }"""


CLIPS_OLD = "gltf.animations.forEach(c=> CLIPS[c.name] = c);"
CLIPS_NEW = """gltf.animations.forEach(c=> CLIPS[c.name] = c);
// KayKit no llama a sus clips Idle/Walk/Run: se resuelven por parecido
CLIPS.Idle = CLIPS.Idle || clipBy(gltf.animations, 'Idle') || gltf.animations[0];
CLIPS.Walk = CLIPS.Walk || clipBy(gltf.animations, 'Walking') || clipBy(gltf.animations, 'Walk') || CLIPS.Idle;
CLIPS.Run  = CLIPS.Run  || clipBy(gltf.animations, 'Running') || CLIPS.Walk;"""


ALT_OLD = "  me.root.scale.setScalar(k);"
ALT_NEW = "  me.root.scale.setScalar(k * (me.root.userData.escalaBase || 1));"


def apply(s: str) -> str:
    assert DATA_OLD in s, "no encuentro la constante DATA"
    s = s.replace(DATA_OLD, DATA_NEW, 1)

    assert CLIPS_OLD in s, "no encuentro el mapa de clips"
    s = s.replace(CLIPS_OLD, CLIPS_NEW, 1)

    assert SCALE_OLD in s, "no encuentro el clonado del humanoide"
    s = s.replace(SCALE_OLD, SCALE_NEW, 1)

    assert ALT_OLD in s, "no encuentro el ajuste de altura del avatar"
    s = s.replace(ALT_OLD, ALT_NEW, 1)
    return s
