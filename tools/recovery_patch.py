#!/usr/bin/env python3
"""Account-free recovery: the code leaves the device it lives in. [P1#38]

The code is the whole identity, so losing the browser used to mean losing the
character, and the P1 plan wanted no accounts on top of it. Nothing here adds
one: the session that still holds the code mints a single-use, ten-minute
token from the worker (`POST /p/<code>/handoff`), shows it as a QR (and as the
link it encodes) so another device adopts the save with one scan, and can mail
the code plus that link to a channel the player controls — the phone's own mail
app for "mail it to me", or a URL they own through `POST /p/<code>/send`.

The other half of the QR lives here too: a link that lands with `#r=<token>`
is redeemed once before the normal boot reads the save, and the token is wiped
from the address bar so a reload or a shared history entry cannot adopt it
again.

The QR encoder is tools/qr_min.js, inlined verbatim: byte mode, EC level L,
versions 1..10 (an 80-byte link is a 37x37 symbol), pinned by
tools/test_qr.mjs.
"""

import os

CSS = r"""  /* ---------- recovery inside the code card ---------- */
  /* the card grew with the QR: on a phone it has to scroll, not run off screen */
  #codeCard{max-height:92vh;overflow-y:auto;overscroll-behavior:contain}
  #ccRec{margin-top:12px;border-top:1px solid rgba(255,255,255,.10);padding-top:11px;text-align:left}
  #ccRec h4{margin:0 0 4px;font-size:10px;letter-spacing:.16em;color:#c2b597;font-weight:600}
  #ccRec p{margin:0 0 9px;color:#8d8272;font-size:10.5px;line-height:1.5;letter-spacing:.03em}
  #ccRec button{width:100%;margin-top:6px}
  #ccRec .fila{display:flex;gap:6px;margin-top:6px}
  #ccRec .fila input{flex:1;min-width:0;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.16);
                     color:#f2e8cf;border-radius:8px;padding:7px 9px;font:inherit;font-size:10.5px;
                     letter-spacing:.02em;text-transform:none;text-align:left;outline:none}
  #ccRec .fila button{width:auto;margin-top:0;padding:7px 12px;flex:0 0 auto}
  #ccRecBox{display:none;margin-top:9px}
  #ccRecBox.on{display:block}
  #ccQrBox{background:#fff;border-radius:8px;padding:7px;display:inline-block;line-height:0}
  #ccQr{width:168px;height:168px;display:block;image-rendering:pixelated}
  #ccLink{display:block;margin-top:6px;color:#6f675a;font-size:9px;line-height:1.4;word-break:break-all;
          letter-spacing:.02em;text-align:left}
  #ccTtl{display:block;margin-top:3px;color:#c2b597;font-size:9.5px;letter-spacing:.1em}
  #ccRecNota{display:block;margin-top:7px;min-height:12px;color:#e08a7a;font-size:10px;line-height:1.4;
             letter-spacing:.02em}
"""

HTML = r"""  <div id="ccRec">
    <h4>RECUPERAR EN OTRO DISPOSITIVO</h4>
    <p>Si pierdes este navegador, el código se va contigo. Llévalo a otro sitio: escanea el código con el móvil o mándalo a un canal tuyo.</p>
    <button id="ccRecGo">MOSTRAR EL CÓDIGO QR</button>
    <div id="ccRecBox">
      <div id="ccQrBox"><canvas id="ccQr" width="37" height="37"></canvas></div>
      <span id="ccLink"></span>
      <span id="ccTtl"></span>
    </div>
    <button id="ccMail">MANDAR EL CÓDIGO A MI CORREO</button>
    <div class="fila">
      <input id="ccUrl" placeholder="https://mi-canal" autocomplete="off" spellcheck="false">
      <button id="ccSend">ENVIAR</button>
    </div>
    <span id="ccRecNota"></span>
  </div>
"""

JS = r"""
// ================= account-free recovery [P1#38] =================
// No accounts: the code stays the identity. What is added is a carrier, so a
// lost browser stops being a lost character. This session mints a single-use,
// ten-minute token from the worker; the QR (and the link it encodes) carries
// it to another device, which redeems it once and adopts the save. The other
// door is a channel the player controls: their own mail app, or a URL they own
// (the worker posts the code plus the one-tap link there, and nothing else).
const HANDOFF_SEG = 600;        // a token lives ten minutes (mirrors the worker)
let handoffToken2 = null;       // the token on screen, if the QR was asked for
let handoffReloj = 0;

function tokenEnHash(){
  const m = /^#r=([0-9a-z]{32})$/i.exec(location.hash || '');
  return m ? m[1].toUpperCase() : null;
}

// the token goes before the address bar keeps it: a reload would re-redeem
function limpiarTokenDeLaUrl(){
  try{ history.replaceState(null, '', location.pathname + location.search); }catch(e){}
}

async function canjearTraspaso(token){
  const r = await fetch(RPGBASE + '/handoff/' + token,
    { method:'POST', headers:{ 'x-dev': devId() }, cache:'no-store' });
  if(!r.ok) return null;         // 404: used, expired or invented, all the same
  const j = await r.json().catch(()=>null);
  return (j && typeof j.code === 'string') ? j.code : null;
}

// A transfer link lands with #r=<token>: redeem it ONCE, then let the normal
// boot read the save as if the code had always been in this browser.
async function canjearSiHayTraspaso(){
  const token = tokenEnHash();
  if(!token) return;
  limpiarTokenDeLaUrl();
  try{
    const code = await canjearTraspaso(token);
    if(code) escribirSync({ code, rev: 0, last: 0 });
    else avisoPortal('ese enlace de traspaso ya se usó o caducó.');
  }catch(e){
    avisoPortal('no se pudo conectar. Revisa la conexión e inténtalo otra vez.');
  }
}

function avisoPortal(texto){
  const err = document.getElementById('gtErr');
  if(err && !err.textContent) err.textContent = texto;
}

async function pedirTraspaso(){
  const s = leerSync();
  if(!s || !s.code) throw new Error('sin código');
  const r = await fetch(RPGBASE + '/p/' + s.code + '/handoff',
    { method:'POST', headers:{ 'x-dev': devId() }, cache:'no-store' });
  if(!r.ok) throw new Error('http ' + r.status);
  return r.json();
}

function enlaceDeTraspaso(token){
  return location.origin + location.pathname + (token ? '#r=' + token : '');
}

// the matrix is drawn one module per pixel and scaled up by CSS, so it stays
// crisp at any size and the quiet zone comes from #ccQrBox
function pintarQr(destino, texto){
  const m = qrMatriz(texto);
  const n = m.length;
  destino.width = n; destino.height = n;
  const ctx = destino.getContext('2d');
  ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, n, n);
  ctx.fillStyle = '#12100c';
  for(let y = 0; y < n; y++){
    for(let x = 0; x < n; x++){ if(m[y][x]) ctx.fillRect(x, y, 1, 1); }
  }
}

function cuentaAtras(seg){
  const reloj = document.getElementById('ccTtl');
  const fin = Date.now() + seg * 1000;
  clearInterval(handoffReloj);
  const pintar = ()=>{
    const s = Math.max(0, Math.round((fin - Date.now()) / 1000));
    reloj.textContent = Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
    if(s <= 0){ clearInterval(handoffReloj); handoffToken2 = null; }
  };
  pintar();
  handoffReloj = setInterval(pintar, 1000);
}

function notaRecuperar(texto){
  const n = document.getElementById('ccRecNota');
  if(n) n.textContent = texto || '';
}

async function mostrarTraspaso(){
  notaRecuperar('');
  try{
    const j = await pedirTraspaso();
    handoffToken2 = j.token;
    const enlace = enlaceDeTraspaso(j.token);
    pintarQr(document.getElementById('ccQr'), enlace);
    document.getElementById('ccLink').textContent = enlace;
    document.getElementById('ccRecBox').classList.add('on');
    cuentaAtras(j.ttl || HANDOFF_SEG);
  }catch(e){
    notaRecuperar('no se pudo preparar el traspaso. Revisa la conexión e inténtalo otra vez.');
  }
}

// "mail it to me": the player's own mail app sends it, so the code never
// passes through anything that is not theirs
function mandarPorCorreo(){
  const s = leerSync();
  if(!s || !s.code) return;
  const enlace = enlaceDeTraspaso(handoffToken2);
  const cuerpo = 'Tu código del Reino de las Cartas: ' + conGuion(s.code) + '\n'
    + (handoffToken2 ? 'Enlace directo (caduca en 10 minutos): ' + enlace + '\n' : '')
    + 'Entra en ' + location.origin + location.pathname + ' y pega el código.';
  location.href = 'mailto:?subject=' + encodeURIComponent('Mi código del Reino de las Cartas')
    + '&body=' + encodeURIComponent(cuerpo);
}

async function mandarACanal(){
  const s = leerSync();
  if(!s || !s.code) return;
  const url = (document.getElementById('ccUrl').value || '').trim();
  if(!url){ notaRecuperar('escribe la dirección de tu canal: https://…'); return; }
  notaRecuperar('enviando…');
  try{
    const r = await fetch(RPGBASE + '/p/' + s.code + '/send', {
      method:'POST',
      headers:{ 'content-type':'application/json', 'x-dev': devId() },
      body: JSON.stringify({ url })
    });
    const j = await r.json().catch(()=>({}));
    if(r.status === 429){ notaRecuperar('demasiados envíos seguidos: espera un minuto.'); return; }
    if(!r.ok){ notaRecuperar('esa dirección no sirve. Tiene que ser una URL https pública.'); return; }
    notaRecuperar(j.delivered
      ? 'enviado a tu canal. Ya puedes cerrar esta ventana.'
      : 'tu canal no respondió. Prueba con otra dirección.');
  }catch(e){
    notaRecuperar('no se pudo conectar. Revisa la conexión e inténtalo otra vez.');
  }
}

(function cablearRecuperacion(){
  const go = document.getElementById('ccRecGo');
  const mail = document.getElementById('ccMail');
  const send = document.getElementById('ccSend');
  const url = document.getElementById('ccUrl');
  const close = document.getElementById('ccClose');
  if(go) go.onclick = ()=> mostrarTraspaso();
  if(mail) mail.onclick = ()=> mandarPorCorreo();
  if(send) send.onclick = ()=> mandarACanal();
  if(url) url.addEventListener('keydown', e=>{ if(e.key === 'Enter') mandarACanal(); });
  if(close) close.addEventListener('click', ()=>{
    clearInterval(handoffReloj);
    handoffToken2 = null;
    const box = document.getElementById('ccRecBox');
    if(box) box.classList.remove('on');
    notaRecuperar('');
  });
  // exposed for the harness: minting, redeeming and the link shape are what
  // tools/test_recovery.mjs drives
  window.__recuperar = {
    tokenEnHash,
    enlaceDeTraspaso,
    canjearSiHayTraspaso,
    mostrarTraspaso,
    mandarACanal,
    qr: (texto)=> qrMatriz(texto),
  };
})();
"""


def apply(s: str) -> str:
    out = s

    def swap(old, new, name):
        nonlocal out
        assert old in out, "recovery: no encontrado " + name
        out = out.replace(old, new, 1)

    qr = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "qr_min.js"),
              encoding="utf-8").read()

    swap("  /* ---------- character creation ---------- */",
         CSS + "  /* ---------- character creation ---------- */", "css")

    # the block lives inside the code card, after the copy/close row
    swap("""  <button id="ccCopy">COPIAR</button>
  <button id="ccClose">YA LO TENGO</button>
</div>""",
         """  <button id="ccCopy">COPIAR</button>
  <button id="ccClose">YA LO TENGO</button>
""" + HTML + """</div>""", "html tarjeta")

    # the recovery block runs before iniciarSesion(), so its consts are alive;
    # the boot waits for a transfer link (the call site, never the definition:
    # loading_patch anchors on that exact opening and both must survive)
    swap("\niniciarSesion();\n// test hook:",
         "\n" + qr + JS + """
// a transfer link is redeemed before the boot reads the save: the portal, the
// outbox and the watchdog all wait for that one redeem
canjearSiHayTraspaso().catch(()=>{}).then(()=> iniciarSesion());
// test hook:""", "js recuperacion")

    return out
