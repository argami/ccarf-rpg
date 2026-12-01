#!/usr/bin/env python3
"""Separa el registro de la carga del mundo.

Durante el registro sólo existe el personaje sobre un plinto: ni terreno, ni
posadas, ni plaza, ni río. Todo eso se construye al pulsar ENTRAR, dentro de
`construirMundo()`. La cámara durante el registro es un retrato cerrado.
"""

CALLS = ["construirPlaza();", "construirCastillo();", "construirPosadas();",
         "construirRio();", "construirPuente();"]

PREVIEW = r"""
// ---------- escenario del registro: sólo el personaje
const prevStage = new THREE.Group();
const prevY = h(0, 0);
const prevPlinth = new THREE.Mesh(
  new THREE.CylinderGeometry(1.25, 1.5, .28, 48),
  new THREE.MeshStandardMaterial({ color: 0x232430, roughness: .95, metalness: .05 }));
prevPlinth.position.y = -.14;
prevPlinth.receiveShadow = true;
const prevHalo = new THREE.Mesh(
  new THREE.RingGeometry(.98, 1.22, 64),
  new THREE.MeshBasicMaterial({ color: 0xb0383a, transparent: true, opacity: .55, side: THREE.DoubleSide }));
prevHalo.rotation.x = -Math.PI / 2;
prevHalo.position.y = .012;
prevStage.add(prevPlinth, prevHalo);
prevStage.position.set(0, prevY, 0);
scene.add(prevStage);
window.__dbg = { me, cam, scene, mobs: (typeof mobs!=='undefined'?mobs:[]), bots };
document.body.classList.add('reg');
document.getElementById('top') && (document.getElementById('top').style.display = 'none');
document.getElementById('hud') && (document.getElementById('hud').style.display = 'none');
document.getElementById('foot') && (document.getElementById('foot').style.display = 'none');
// las etiquetas de nombre de los bots tampoco deben verse
document.querySelectorAll('.tag').forEach(t => t.style.display = 'none');
// los bichos de las zonas ya cargadas no deben flotar sobre el vacío
const visMobs = v => { try { mobs.forEach(m => { const o = m.root || m.mesh || m.el; if (o) o.visible = v; }); } catch (e) {} };
visMobs(false);
const visBots = v => { try { bots.forEach(b => { if (b.root) b.root.visible = v; }); } catch (e) {} };
visBots(false);
"""

ENTER = r"""
  // el registro deja de existir: plinto fuera, HUD dentro
  if (prevStage.parent) scene.remove(prevStage);
  document.body.classList.remove('reg');
  document.getElementById('top') && (document.getElementById('top').style.display = '');
  document.getElementById('hud') && (document.getElementById('hud').style.display = '');
  document.getElementById('foot') && (document.getElementById('foot').style.display = '');
  visMobs(true);
  visBots(true);
  if (!mundoListo) { construirMundo(); mundoListo = true; }
"""


def apply(s: str) -> str:
    # 1) las piezas del mundo se llaman dentro de construirMundo, no al cargar
    if "mundoListo" not in s:
        s = s.replace("function construirMundo(){",
                      "let mundoListo = false;\nfunction construirMundo(){", 1)
    for c in CALLS:
        s = s.replace("\n" + c, "")
        s = s.replace(c + "\n", "")

    body = "".join("  %s\n" % c for c in CALLS)
    if "mundoListo = true" not in s.split("function construirMundo(){")[1][:4000]:
        s = s.replace("function construirMundo(){\n",
                      "function construirMundo(){\n" + body, 1)

    # 2) retrato: el avatar posa sobre el plinto, en el origen
    old_paint = """  const z = ZONAS_INICIO.find(x=>x.id === zonaElegida);
  const p = INNS[z.id - 1];
  me.pos.set(p.x + 7, 0, p.z + 17);
  me.heading = 0;
  me.root.rotation.y = 0;      // de cara a la cámara: así te ves mientras eliges
  me.root.position.set(me.pos.x, h(me.pos.x, me.pos.z), me.pos.z);"""
    new_paint = """  me.pos.set(0, 0, 0);           // el registro no conoce el mapa
  me.heading = 0;
  me.root.rotation.y = 0;        // de cara a la cámara
  me.root.position.set(0, h(0, 0), 0);"""
    assert old_paint in s, "no encuentro pintarAvatar"
    s = s.replace(old_paint, new_paint, 1)

    # 3) cámara: retrato cerrado mientras no se juega
    old_cam = """  const groundY = h(me.pos.x, me.pos.z);
  const target = new THREE.Vector3(me.pos.x, groundY + 1.75, me.pos.z);
  const cp = Math.cos(camPitch);
  const desired = new THREE.Vector3(
    target.x + Math.sin(camYaw) * cp * camDist,
    target.y + Math.sin(camPitch) * camDist + 0.9,
    target.z + Math.cos(camYaw) * cp * camDist);"""
    new_cam = """  const groundY = h(me.pos.x, me.pos.z);
  const eRetrato = !jugando;
  const dist = eRetrato ? 3.6 : camDist;
  const target = new THREE.Vector3(me.pos.x, groundY + (eRetrato ? 1.15 : 1.75), me.pos.z);
  const cp = Math.cos(eRetrato ? 0.04 : camPitch);
  const desired = new THREE.Vector3(
    target.x + Math.sin(eRetrato ? camYaw : camYaw) * cp * dist,
    target.y + Math.sin(eRetrato ? 0.04 : camPitch) * dist + (eRetrato ? 0.55 : 0.9),
    target.z + Math.cos(eRetrato ? camYaw : camYaw) * cp * dist);"""
    assert old_cam in s, "no encuentro el bloque de cámara"
    s = s.replace(old_cam, new_cam, 1)

    # 4) el plinto existe desde el principio; al entrar se retira y se alza el mundo
    if "prevStage" not in s:
        marker = "pintarAvatar();\n\n// ---------------- entrada"
        assert marker in s
        s = s.replace(marker, PREVIEW + "\npintarAvatar();\n\n// ---------------- entrada", 1)

    if "if (!mundoListo)" not in s:
        anchor = "  document.getElementById('chargen').classList.add('off');\n"
        assert anchor in s
        s = s.replace(anchor, anchor + ENTER, 1)

    # 5) el retrato se centra en el espacio libre que deja el panel
    old_render = "  cam.position.copy(camPos); cam.lookAt(camLook);"
    new_render = '''  if (eRetrato) {
    try {
      const W = innerWidth, H = innerHeight;
      const g = document.getElementById('cgGo').getBoundingClientRect();
      const frac = Math.min(.5, Math.max(.16, (g.left / 2) / W));
      cam.setViewOffset(W, H, Math.round((.5 - frac) * W), 0, W, H);
      // los modelos de zona que llegan tarde tampoco deben asomar
      if (typeof mobs !== 'undefined') mobs.forEach(m => { const o = m.root || m.mesh; if (o && o.visible) o.visible = false; });
      if (typeof bots !== 'undefined') bots.forEach(b => { if (b.root && b.root.visible) b.root.visible = false; });
    } catch (e) {}
  } else if (cam.view && cam.view.enabled) cam.clearViewOffset();
  cam.position.copy(camPos); cam.lookAt(camLook);'''
    assert old_render in s, "no encuentro el render de cámara"
    s = s.replace(old_render, new_render, 1)

    # 6) en el registro no se actualiza nada del mundo: ni bichos, ni bots, ni duelos
    for bloque in ("mobs.forEach(", "bots.forEach("):
        s = s.replace("  " + bloque, "  if (jugando) " + bloque)

    return s
