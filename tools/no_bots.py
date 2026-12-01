#!/usr/bin/env python3
"""Out with the filler bots: the world is populated by real players.

There used to be three puppets (mia, dani, rut) strolling in orbits so the plaza
would not feel empty. They are removed: they gave the impression of connected
people who did not exist. The `bots` array is kept empty so the debugger and the
camera hooks that read it keep working.
"""

BOTS_OLD = """const bots = [
  spawn('mia', '#9dbdf0', -7, -12, false),
  spawn('dani', '#a8d6a8', 9, -18, false),
  spawn('rut', '#e8dfc8', -14, -4, false),
];

// cada bot pasea por su órbita
bots.forEach((b,i)=>{
  b.orbit = {r: 9+i*4, a: i*2.1, w: 0.16+i*0.04, cx: [-6,10,-13][i], cz: [-16,-20,-6][i]};
});"""

BOTS_NEW = """// sin bots de relleno: al mundo solo entran jugadores de verdad
const bots = [];"""

LOOP_OLD = """  // bots
  if (jugando) bots.forEach(b=>{
    if(!SHOT){
      b.orbit.a += b.orbit.w*dt;
      const nx = b.orbit.cx + Math.cos(b.orbit.a)*b.orbit.r;
      const nz = b.orbit.cz + Math.sin(b.orbit.a)*b.orbit.r;
      const d = new THREE.Vector3(nx-b.pos.x, 0, nz-b.pos.z);
      if(d.length() > .01){
        d.normalize();
        b.pos.addScaledVector(d, 2.4*dt);
        b.root.rotation.y = Math.atan2(d.x, d.z) + Math.PI;
      }
      setClip(b, 'walk');
    } else {
      setClip(b, 'walk');
      b.mixer.setTime(SHOT_T + (b.name.length%3)*0.17);
    }
  });

"""

LOOP_NEW = ""

PVP_OLD = "if(QS.get('duel') === 'pvp') empezarDuelo('pvp', bots[1]);"
PVP_NEW = "if(QS.get('duel') === 'pvp' && bots[1]) empezarDuelo('pvp', bots[1]);"


def apply(s: str) -> str:
    out = s

    def swap(old, new, name):
        nonlocal out
        assert old in out, "no_bots: no encontrado " + name
        out = out.replace(old, new, 1)

    swap(BOTS_OLD, BOTS_NEW, "creación de bots")
    swap(LOOP_OLD, LOOP_NEW, "bucle de bots")
    swap(PVP_OLD, PVP_NEW, "gancho de duelo pvp")
    return out
