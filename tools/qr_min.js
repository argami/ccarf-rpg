/* Minimal QR code encoder: byte mode, error correction level L, versions 1..10.
 *
 * The recovery card needs one QR and nothing else: a one-tap link for the
 * other device. Pulling a QR library into the build for that would add more
 * code than the encoder itself, so this is the encoder, written to the spec
 * (ISO/IEC 18004) and pinned against an independent implementation by
 * tools/test_qr.mjs: same payload, same version, same mask, same matrix.
 *
 * No imports and no exports: the build inlines this file into the game's
 * module, and the test loads it with new Function().
 */

/* Version table for EC level L: [ecc codewords per block,
 * blocks of group 1, data codewords per block of group 1,
 * blocks of group 2, data codewords per block of group 2] */
const QR_V = [
  null,
  [7, 1, 19, 0, 0], [10, 1, 34, 0, 0], [15, 1, 55, 0, 0], [20, 1, 80, 0, 0],
  [26, 1, 108, 0, 0], [18, 2, 68, 0, 0], [20, 2, 78, 0, 0], [24, 2, 97, 0, 0],
  [30, 2, 116, 0, 0], [18, 2, 68, 2, 69],
];

/* Alignment pattern centres per version (the spec's table for 1..10). */
const QR_ALIN = [
  null, [], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34], [6, 22, 38],
  [6, 24, 42], [6, 26, 46], [6, 28, 50],
];

const QR_L = 1;          // EC level L is 0b01 in the format information
const QR_GF_EXP = new Uint8Array(512);
const QR_GF_LOG = new Uint8Array(256);

(function qrGalois() {
  let x = 1;
  for (let i = 0; i < 255; i++) {
    QR_GF_EXP[i] = x;
    QR_GF_LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;      // primitive polynomial of GF(256)
  }
  for (let i = 255; i < 512; i++) QR_GF_EXP[i] = QR_GF_EXP[i - 255];
})();

function qrMul(a, b) {
  if (a === 0 || b === 0) return 0;
  return QR_GF_EXP[QR_GF_LOG[a] + QR_GF_LOG[b]];
}

/** Reed-Solomon codewords for one block: the generator polynomial is built
 *  from (x - a^i) for i in 0..grado-1, then the data is divided by it. */
function qrRs(datos, grado) {
  let gen = [1];
  for (let i = 0; i < grado; i++) {
    const siguiente = new Array(gen.length + 1).fill(0);
    for (let j = 0; j < gen.length; j++) {
      siguiente[j] ^= gen[j];
      siguiente[j + 1] ^= qrMul(gen[j], QR_GF_EXP[i]);
    }
    gen = siguiente;
  }
  const resto = new Array(grado).fill(0);
  for (const d of datos) {
    const factor = d ^ resto[0];
    resto.shift();
    resto.push(0);
    if (factor !== 0) {
      for (let i = 0; i < grado; i++) resto[i] ^= qrMul(gen[i + 1], factor);
    }
  }
  return resto;
}

function qrDatosDeVersion(v) {
  const [, b1, d1, b2, d2] = QR_V[v];
  return b1 * d1 + b2 * d2;
}

/** The smallest version whose data capacity fits `len` bytes. */
function qrVersion(len) {
  for (let v = 1; v <= 10; v++) {
    const cabecera = v >= 10 ? 4 + 16 : 4 + 8;
    if (Math.ceil((cabecera + 8 * len) / 8) <= qrDatosDeVersion(v)) return v;
  }
  throw new Error('texto demasiado largo para el QR');
}

/** Mode indicator, character count, the bytes, the terminator and the pad
 *  codewords, as an array of codewords. */
function qrBits(v, bytes) {
  const bits = [];
  const poner = (valor, ancho) => {
    for (let i = ancho - 1; i >= 0; i--) bits.push((valor >>> i) & 1);
  };
  poner(0b0100, 4);                        // byte mode
  poner(bytes.length, v >= 10 ? 16 : 8);
  for (const b of bytes) poner(b, 8);
  const capacidad = qrDatosDeVersion(v) * 8;
  for (let i = 0; i < 4 && bits.length < capacidad; i++) bits.push(0);
  while (bits.length % 8 !== 0) bits.push(0);
  const codigos = [];
  for (let i = 0; i < bits.length; i += 8) {
    let b = 0;
    for (let j = 0; j < 8; j++) b = (b << 1) | bits[i + j];
    codigos.push(b);
  }
  // the spec's two pad codewords alternate until the version is full
  for (let i = 0; codigos.length < qrDatosDeVersion(v); i++) codigos.push(i % 2 === 0 ? 0xec : 0x11);
  return codigos;
}

/** Split into blocks, add the error correcting codewords to each and
 *  interleave, which is the order the matrix wants. */
function qrInterleave(v, codigos) {
  const [ecc, b1, d1, b2, d2] = QR_V[v];
  const bloques = [];
  let pos = 0;
  for (let i = 0; i < b1; i++) { bloques.push(codigos.slice(pos, pos + d1)); pos += d1; }
  for (let i = 0; i < b2; i++) { bloques.push(codigos.slice(pos, pos + d2)); pos += d2; }
  const salida = [];
  const maxDatos = Math.max(...bloques.map((b) => b.length));
  for (let i = 0; i < maxDatos; i++) {
    for (const b of bloques) if (i < b.length) salida.push(b[i]);
  }
  const correcciones = bloques.map((b) => qrRs(b, ecc));
  for (let i = 0; i < ecc; i++) {
    for (const c of correcciones) salida.push(c[i]);
  }
  return salida;
}

/** Finder patterns with their separators, timing rows, alignment patterns,
 *  the dark module and the reserved cells of the format/version information. */
function qrFunciones(v, n, m, res) {
  const poner = (x, y, valor) => {
    if (x < 0 || y < 0 || x >= n || y >= n) return;
    m[y][x] = valor ? 1 : 0;
    res[y][x] = true;
  };
  const buscador = (ox, oy) => {
    for (let y = -1; y <= 7; y++) {
      for (let x = -1; x <= 7; x++) {
        const dentro = x >= 0 && x <= 6 && y >= 0 && y <= 6;
        const borde = x === 0 || x === 6 || y === 0 || y === 6;
        const centro = x >= 2 && x <= 4 && y >= 2 && y <= 4;
        poner(ox + x, oy + y, dentro && (borde || centro));
      }
    }
  };
  buscador(0, 0);
  buscador(n - 7, 0);
  buscador(0, n - 7);

  for (let i = 8; i < n - 8; i++) {           // timing
    poner(i, 6, i % 2 === 0);
    poner(6, i, i % 2 === 0);
  }

  const centros = QR_ALIN[v];
  for (const cy of centros) {
    for (const cx of centros) {
      // the three corners already hold a finder pattern
      if ((cx === 6 && cy === 6) || (cx === 6 && cy === n - 7) || (cx === n - 7 && cy === 6)) continue;
      for (let dy = -2; dy <= 2; dy++) {
        for (let dx = -2; dx <= 2; dx++) {
          const borde = Math.abs(dx) === 2 || Math.abs(dy) === 2;
          poner(cx + dx, cy + dy, borde || (dx === 0 && dy === 0));
        }
      }
    }
  }

  for (let i = 0; i <= 8; i++) {              // format information areas
    if (!res[8][i]) { m[8][i] = 0; res[8][i] = true; }
    if (!res[i][8]) { m[i][8] = 0; res[i][8] = true; }
  }
  for (let i = 0; i < 8; i++) {
    if (!res[8][n - 1 - i]) { m[8][n - 1 - i] = 0; res[8][n - 1 - i] = true; }
    if (!res[n - 1 - i][8]) { m[n - 1 - i][8] = 0; res[n - 1 - i][8] = true; }
  }
  poner(8, n - 8, true);                      // dark module

  if (v >= 7) {
    const info = qrVersionInfo(v);
    for (let i = 0; i < 18; i++) {
      const bit = (info >>> i) & 1;
      const a = Math.floor(i / 3);
      const b = i % 3;
      poner(n - 11 + b, a, bit);
      poner(a, n - 11 + b, bit);
    }
  }
}

/** 18 bits: version (6) plus a BCH(18,6) check. */
function qrVersionInfo(v) {
  let resto = v;
  for (let i = 0; i < 12; i++) resto = (resto << 1) ^ ((resto >>> 11) * 0x1f25);
  return (v << 12) | resto;
}

/** 15 bits: EC level and mask, plus a BCH(15,5) check, XORed with the spec's
 *  fixed pattern. */
function qrFormatoInfo(mask) {
  const datos = (QR_L << 3) | mask;
  let resto = datos;
  for (let i = 0; i < 10; i++) resto = (resto << 1) ^ ((resto >>> 9) * 0x537);
  return ((datos << 10) | resto) ^ 0x5412;
}

function qrFormato(n, m, mask) {
  const info = qrFormatoInfo(mask);
  for (let i = 0; i < 15; i++) {
    const bit = (info >>> i) & 1;
    // first copy: around the top-left finder
    if (i < 6) m[i][8] = bit;
    else if (i < 8) m[i + 1][8] = bit;
    else if (i === 8) m[7][8] = bit;
    else m[8][14 - i] = bit;
    // second copy: split between the other two finders
    if (i < 8) m[8][n - 1 - i] = bit;
    else m[n - 7 + (i - 8)][8] = bit;
  }
  m[n - 8][8] = 1;                            // the dark module survives both
}

/** The data bits snake up and down in two-module columns, skipping the
 *  function patterns and the vertical timing column. */
function qrDatos(n, m, res, codigos) {
  let bit = 0;
  let subiendo = true;
  for (let col = n - 1; col > 0; col -= 2) {
    if (col === 6) col = 5;
    for (let paso = 0; paso < n; paso++) {
      const y = subiendo ? n - 1 - paso : paso;
      for (let i = 0; i < 2; i++) {
        const x = col - i;
        if (res[y][x]) continue;
        const valor = bit < codigos.length * 8
          ? (codigos[bit >> 3] >>> (7 - (bit & 7))) & 1
          : 0;
        m[y][x] = valor;
        bit++;
      }
    }
    subiendo = !subiendo;
  }
}

const QR_MASCARA = [
  (x, y) => (x + y) % 2 === 0,
  (x, y) => y % 2 === 0,
  (x, y) => x % 3 === 0,
  (x, y) => (x + y) % 3 === 0,
  (x, y) => (Math.floor(y / 2) + Math.floor(x / 3)) % 2 === 0,
  (x, y) => ((x * y) % 2) + ((x * y) % 3) === 0,
  (x, y) => (((x * y) % 2) + ((x * y) % 3)) % 2 === 0,
  (x, y) => (((x + y) % 2) + ((x * y) % 3)) % 2 === 0,
];

/** XOR the mask over every module that is not a function pattern (the format
 *  information is written separately, so it is left alone). */
function qrMascara(n, m, res, mask) {
  const f = QR_MASCARA[mask];
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      if (res[y][x]) continue;
      if (f(x, y)) m[y][x] ^= 1;
    }
  }
}

/** The four penalty rules of the spec: long runs, 2x2 blocks, finder-like
 *  patterns and the dark/light balance. */
function qrPena(n, m) {
  let pena = 0;
  const linea = (get) => {
    let total = 0;
    let corrida = 1;
    for (let i = 1; i < n; i++) {
      if (get(i) === get(i - 1)) {
        corrida++;
      } else {
        if (corrida >= 5) total += 3 + (corrida - 5);
        corrida = 1;
      }
    }
    if (corrida >= 5) total += 3 + (corrida - 5);
    // the finder-like sequence, with the four light modules on either side
    let bits = '';
    for (let i = 0; i < n; i++) bits += get(i) ? '1' : '0';
    for (const patron of ['10111010000', '00001011101']) {
      let desde = 0;
      for (;;) {
        const i = bits.indexOf(patron, desde);
        if (i < 0) break;
        total += 40;
        desde = i + 1;
      }
    }
    return total;
  };
  for (let y = 0; y < n; y++) pena += linea((x) => m[y][x]);
  for (let x = 0; x < n; x++) pena += linea((y) => m[y][x]);
  for (let y = 0; y < n - 1; y++) {
    for (let x = 0; x < n - 1; x++) {
      const v = m[y][x];
      if (v === m[y][x + 1] && v === m[y + 1][x] && v === m[y + 1][x + 1]) pena += 3;
    }
  }
  let oscuros = 0;
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) oscuros += m[y][x];
  const porcentaje = (oscuros * 100) / (n * n);
  pena += Math.floor(Math.abs(porcentaje - 50) / 5) * 10;
  return pena;
}

/** The matrix of a QR for `texto`: an array of rows of 0/1, n * n. */
function qrMatriz(texto) {
  const bytes = new TextEncoder().encode(String(texto));
  const v = qrVersion(bytes.length);
  const n = 17 + 4 * v;
  const codigos = qrInterleave(v, qrBits(v, bytes));
  const m = [];
  const res = [];
  for (let y = 0; y < n; y++) {
    m.push(new Array(n).fill(0));
    res.push(new Array(n).fill(false));
  }
  qrFunciones(v, n, m, res);
  qrDatos(n, m, res, codigos);
  let mejor = 0;
  let mejorPena = Infinity;
  for (let mask = 0; mask < 8; mask++) {
    qrMascara(n, m, res, mask);
    qrFormato(n, m, mask);
    const pena = qrPena(n, m);
    if (pena < mejorPena) { mejorPena = pena; mejor = mask; }
    qrMascara(n, m, res, mask);              // take the mask off again
  }
  qrMascara(n, m, res, mejor);
  qrFormato(n, m, mejor);
  return m;
}
