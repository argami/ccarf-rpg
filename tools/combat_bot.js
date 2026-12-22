// A beginner, played by the harness, against the real duel code ([P1#25]).
//
// The measurement needs the same player in both arms: same accuracy, same
// order of answers, same number of fights. This script drives the page the way
// a person would — stand next to a creature, answer, close the result screen —
// but with a seeded coin instead of a human, so `before` and `after` differ
// only in the tuning under test.
//
// It reads the player through hooks both arms already expose
// (`__dbg.duelo.exp`, `__dbg.castillo.lvl`, `__dbg.vida.hp`), never through the
// tuned constants, so the same file runs against the base branch.
//
// Parameters (seeded by the previous probe step in `window.__btp`): `acc`
// per-question accuracy (default 0.766, the measured deck accuracy), `duelos`
// fights in the session, `seed` the RNG seed.
// Results land in `window.__bt` and in the `respuesta`/`muerte`/`sube_nivel`
// events the page already emits (P1#23).
(() => {
  const Q = Object.assign(Object.fromEntries(new URLSearchParams(location.search)),
                          window.__btp || {});
  const ACC = Q.acc != null ? +Q.acc : 0.766;
  const META = Math.max(1, +(Q.duelos || 8));
  let seed = (+(Q.seed || 1)) >>> 0 || 1;
  const rnd = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  const B = window.__bt = {
    acc: ACC, meta: META, duelos: 0, gana: 0, pierde: 0, muerte: 0, niveles: 0,
    ok: 0, ko: 0, hpMin: 999, exp0: null, lvl0: null, exp: 0, lvl: 1,
    arranque: Date.now(), fin: false, nota: '', sinDuelo: 0, seed: 0,
    params: null, relojes: [],
  };
  const $ = id => document.getElementById(id);
  const esperar = ms => new Promise(r => setTimeout(r, ms));
  const D = () => (window.__dbg.duelo && window.__dbg.duelo.D) || null;
  const exp = () => {
    const e = window.__dbg.duelo && window.__dbg.duelo.exp;
    return typeof e === 'number' ? e : 0;
  };
  const lvl = () => (window.__dbg.castillo && window.__dbg.castillo.lvl) || 1;
  const hp = () => (window.__dbg.vida && typeof window.__dbg.vida.hp === 'number')
    ? window.__dbg.vida.hp : 0;
  const muerto = () => !!($('death') && $('death').classList.contains('on'));
  const C = () => window.__dbg.combate || null;

  if (C()) {
    B.params = { dmg: C().dmg, premios: C().premios, expNivel: C().expNivel,
                 lectura: C().lectura, hpBase: C().hpBase };
  }
  B.exp0 = exp(); B.lvl0 = lvl(); B.exp = B.exp0; B.lvl = B.lvl0;

  async function abrirDuelo() {
    // stand 6 m off a creature that is not dead; it plants itself and opens
    // the fight on its own (contact_patch), which is how a player gets in
    const mobs = window.__dbg.mobs.filter(m => m && !m.dead && m.pos && m.g);
    for (let k = 0; k < 6; k++) {
      const m = mobs[Math.floor(rnd() * mobs.length)];
      if (!m) continue;
      try { window.__dbg.me.pos.set(m.pos.x + 5.5, 0, m.pos.z + 5.5); } catch (e) { continue; }
      for (let i = 0; i < 40; i++) {          // <= 6 s per attempt
        if (D()) return true;
        if (muerto()) return false;
        await esperar(150);
      }
    }
    return false;
  }

  async function responder() {
    const d = D();
    if (!d || d.locked) return false;
    const c = d.preguntas[d.i];
    const acierta = rnd() < ACC;
    const idx = acierta ? c.c : (c.c + 1) % c.o.length;
    if (acierta) B.ok++; else B.ko++;
    const palabras = ((c.s || '') + ' ' + (c.q || '') + ' ' + (c.o || []).join(' '))
      .split(/\s+/).filter(Boolean).length;
    B.relojes.push({ palabras, t0: d.t0, i: d.i, n: d.nPreg || d.preguntas.length });
    await esperar(500);                        // a human is not instantaneous
    if (D() && !D().locked) window.__dbg.duelo.responder(idx);
    return true;
  }

  async function jugar() {
    let vueltas = 0;
    while (B.duelos < META && vueltas++ < 4000) {
      B.hpMin = Math.min(B.hpMin, hp() || 999);
      if (muerto()) {
        B.muerte++; B.duelos++;
        for (let i = 0; i < 80 && muerto(); i++) await esperar(100);
        await esperar(400);
        continue;
      }
      const d = D();
      if (d) {
        const antes = { exp: exp(), lvl: lvl() };
        if (!(await responder())) { await esperar(200); continue; }
        for (let i = 0; i < 200; i++) {        // until this fight resolves
          await esperar(100);
          if (!D() || muerto()) break;
          await responder();
        }
        await esperar(300);
        const e2 = exp(), l2 = lvl();
        if (l2 > antes.lvl) B.niveles += l2 - antes.lvl;
        B.exp = e2; B.lvl = l2;
        if (e2 > antes.exp) B.gana++;
        else if (!muerto()) B.pierde++;
        B.duelos++;
        if (muerto()) continue;
        const cerrar = $('dClose');            // result screen: back to the world
        if (cerrar) { try { cerrar.click(); } catch (e) {} }
        await esperar(700);
      } else {
        const du = $('duel');
        if (du && du.classList.contains('on')) {   // result screen is still up
          const cerrar = $('dClose');
          if (cerrar) { try { cerrar.click(); } catch (e) {} }
          await esperar(500); continue;
        }
        const rp = $('rpClose');                   // review overlay after a fight
        if (rp && $('repa') && $('repa').classList.contains('on')) {
          try { rp.click(); } catch (e) {}
          await esperar(250);
        }
        if (!(await abrirDuelo())) { B.sinDuelo++; await esperar(300); }
      }
    }
    B.exp = exp(); B.lvl = lvl();
    B.seed = seed;
    B.minutos = Math.round((Date.now() - B.arranque) / 600) / 100;
    B.fin = true;
    return B;
  }

  jugar().catch(e => { B.nota = String(e && e.message || e); B.fin = true; });
  window.__btEstado = () => {
    const d = D();
    const res = $('dRes');
    const repa = $('repa');
    return {
      duelo: !!d, locked: d ? !!d.locked : null, i: d ? d.i : null,
      nPreg: d ? (d.nPreg || d.preguntas.length) : null, t: d ? Math.round(d.t) : null,
      t0: d ? d.t0 : null, kind: d ? d.kind : null,
      dRes: res ? String(res.textContent || '').slice(0, 40) : null,
      cerrar: !!$('dClose'), induell: document.body.classList.contains('induell'),
      repa: repa ? repa.className : null, hp: hp(), exp: exp(), lvl: lvl(),
      muerto: muerto(), duelos: B.duelos, sinDuelo: B.sinDuelo,
    };
  };
  return 'bot arrancado: acc=' + ACC + ' meta=' + META;
})();
