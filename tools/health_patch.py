#!/usr/bin/env python3
"""Health comes back on its own: without this, losing a duel left you hurt forever.
In cities rest is much faster, which is what one expects from an inn."""

BLOQUE = r"""
// ---------------- vida: se recupera con el tiempo
let hpAcum = 0;
function regenVida(dt){
  if(!jugando || G.dead || G.inDuel) return;
  if(G.hp >= G.hpMax){ hpAcum = 0; return; }
  const enPueblo = (typeof enCiudad === 'function') && enCiudad(me.pos.x, me.pos.z);
  hpAcum += dt * (enPueblo ? 3 : 1.2);        // vida por segundo
  if(hpAcum >= 1){
    const n = Math.floor(hpAcum);
    hpAcum -= n;
    G.hp = Math.min(G.hpMax, G.hp + n);
    syncHUD();
  }
}
try { window.__dbg.vida = { get hp(){ return G.hp; }, get hpMax(){ return G.hpMax; }, herir, regen: regenVida }; } catch(e) {}
"""


def apply(out):
    ancla = "  pvpTick(dt);"
    assert ancla in out, "ancla tick del jugador"
    out = out.replace(ancla, ancla + "\n  regenVida(dt);   // la vida vuelve sola, más rápido en las posadas", 1)
    marca = "// ---------------- bucle"
    assert marca in out, "ancla del bucle"
    return out.replace(marca, BLOQUE.strip() + "\n\n" + marca, 1)


def post_patch(out):
    return out
