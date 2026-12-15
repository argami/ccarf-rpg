"""Twice the creatures per territory, three sizes (1, 2 and 3 questions) and
the inns much further from the castle."""

VIEJO_PLAN = """function planZona(z){
  const t = TERRITORIOS[z.id] || [];
  return t.map(q => ({ zone:z, id:q[0], boss:!!q[2], x:q[3], z:q[4],
                       h: q[2] ? 4.6 : 2.1 + (z.id % 3) * 0.45, poly:q[5] }));
}"""

NUEVO_PLAN = """// three sizes: small (1 question), medium (2) and large/boss (3)
const TALLAS = [2.0, 2.9, 3.8];
const POR_ZONA = 10;          // the same creatures in every zone, not counting bosses

function puntosDentro(poly, n){
  let x0 = 1e9, x1 = -1e9, z0 = 1e9, z1 = -1e9;
  for(const p of poly){ x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]);
                        z0 = Math.min(z0, p[1]); z1 = Math.max(z1, p[1]); }
  const cand = [];
  for(let i = 1; i <= 7; i++) for(let j = 1; j <= 7; j++){
    const x = x0 + (x1 - x0) * i / 8, z = z0 + (z1 - z0) * j / 8;
    if(enPoligono(x, z, poly)) cand.push([x, z]);
  }
  if(!cand.length) cand.push([(x0 + x1) / 2, (z0 + z1) / 2]);
  const out = [];
  for(let k = 0; k < n; k++) out.push(cand[Math.floor(k * cand.length / n) % cand.length]);
  return out;
}

function planZona(z){
  const t = TERRITORIOS[z.id] || [];
  const plan = [];
  t.filter(q => !!q[2]).forEach(q => {
    plan.push({ zone:z, id:q[0], boss:true, x:q[3], z:q[4], h:4.6, poly:q[5] });
  });
  const presas = t.filter(q => !q[2]);
  if(!presas.length) return plan;
  const reparto = presas.map(q => puntosDentro(q[5] || [[q[3], q[4]]], 4));
  for(let i = 0; i < POR_ZONA; i++){
    const k = i % presas.length;
    const q = presas[k];
    const puntos = reparto[k];
    const p = puntos[Math.floor(i / presas.length) % puntos.length];
    plan.push({ zone:z, id:q[0], boss:false, x:p[0], z:p[1],
                h:TALLAS[plan.length % TALLAS.length], poly:q[5] });
  }
  return plan;
}"""


def apply(out):
    # 1) twice the creatures and three sizes
    if VIEJO_PLAN in out:
        out = out.replace(VIEJO_PLAN, NUEVO_PLAN, 1)

    # 2) how many questions each creature asks depending on its size
    out = out.replace("  if(!d.sinLinea) mob.terrLine = lineaTerritorio(mob);\n",
                      "  mob.qs = d.h >= 4 ? 3 : d.h >= 2.4 ? 2 : 1;   // questions by size\n"
                      "  if(!d.sinLinea) mob.terrLine = lineaTerritorio(mob);\n", 1)

    # 3) the duel asks the right number and is won with half plus one
    out = out.replace("""  const preguntas = [];
  for(let i=0;i<3;i++){""",
"""  const preguntas = [];
  const nPreg = kind === 'pvp' ? 3 : Math.max(1, Math.min(3, (foe && foe.qs) || 3));
  for(let i = 0; i < nPreg; i++){""", 1)
    out = out.replace("""  D = { kind, foe, dom, preguntas, i:0, aciertos:0, fallos:0, foeAciertos:0,""",
"""  D = { kind, foe, dom, preguntas, nPreg, necesarias: kind === 'pvp' ? 2 : Math.ceil(nPreg / 2),
        i:0, aciertos:0, fallos:0, foeAciertos:0,""", 1)
    out = out.replace("$('dKind').textContent = kind==='pvp' ? 'duelo espejo' : 'criatura · 3 preguntas';",
                      "$('dKind').textContent = kind==='pvp' ? 'duelo espejo' :\n    'criatura · ' + nPreg + (nPreg === 1 ? ' pregunta' : ' preguntas');", 1)
    out = out.replace("const foePct = D.kind==='pvp' ? 100 : Math.min(100, D.aciertos / 2 * 100);",
                      "const foePct = D.kind==='pvp' ? 100 : Math.min(100, D.aciertos / D.necesarias * 100);", 1)
    out = out.replace("if(D.i >= 3 || D.aciertos >= 2) terminar(D.aciertos >= 2 ? 'gana' : 'pierde');",
                      "if(D.i >= D.nPreg || D.aciertos >= D.necesarias) terminar(D.aciertos >= D.necesarias ? 'gana' : 'pierde');", 1)
    # the twin inside agotado(): the first replace only caught the answer branch,
    # so timing out against a one-question creature indexed past D.preguntas and
    # preguntar() threw, leaving G.inDuel stuck with the card frozen
    agotado_viejo = "if(D.i >= 3 || D.aciertos >= 2) terminar(D.aciertos >= 2 ? 'gana' : 'pierde');"
    assert out.count(agotado_viejo) == 1, "ancla agotado: expected exactly one leftover hardcoded limit"
    out = out.replace(agotado_viejo,
                      "if(D.i >= D.nPreg || D.aciertos >= D.necesarias) terminar(D.aciertos >= D.necesarias ? 'gana' : 'pierde');", 1)

    # 4) the inns, much further back
    for a, b in (
        ("{id:'P1', zone:1, nombre:'Posada de la Pradera', x:0,   z:182}",
         "{id:'P1', zone:1, nombre:'Posada de la Pradera', x:0,   z:420}"),
        ("{id:'P2', zone:2, nombre:'Posada del Desierto',  x:170, z:56}",
         "{id:'P2', zone:2, nombre:'Posada del Desierto',  x:400, z:130}"),
        ("{id:'P3', zone:3, nombre:'Posada de la Nieve',   x:-170, z:56}",
         "{id:'P3', zone:3, nombre:'Posada de la Nieve',   x:-400, z:130}"),
        ("{id:'P4', zone:4, nombre:'Posada del Bosque',    x:106, z:-146}",
         "{id:'P4', zone:4, nombre:'Posada del Bosque',    x:248, z:-341}"),
        ("{id:'P5', zone:5, nombre:'Posada de la Sabana',  x:-176, z:-222}",
         "{id:'P5', zone:5, nombre:'Posada de la Sabana',  x:-248, z:-341}"),
        ("const INN_SPOTS = [[0,182],[170,56],[-170,56],[106,-146],[-176,-222],[0,120]];",
         "const INN_SPOTS = [[0,420],[400,130],[-400,130],[248,-341],[-248,-341],[0,190]];"),
    ):
        out = out.replace(a, b, 1)

    return out
