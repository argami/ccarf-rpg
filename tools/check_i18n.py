"""Check that every Spanish string the game renders is covered by tools/i18n.json.

The live translator (tools/language_patch.py) rewrites text nodes and the
title/placeholder/aria-label attributes with an es->en table plus a word-level
fallback. A Spanish literal the table cannot fully consume stays partially
Spanish in the English view - exactly the "tu codigo of player" class of bug.
This script re-implements that translator (including the padded edge retry of
_texto) and verifies the strings the game actually renders:

  - static text nodes and title/placeholder/aria-label values of the built HTML,
  - string literals sitting next to render sinks (innerHTML/textContent/title
    assignments, toast/toast2/confirmar calls, insertAdjacentHTML); the literals
    of one window are also checked merged, because concatenation pieces only
    translate as a whole,
  - literals inside small result maps (const lines = { gana: "...", ... }).

Two rules keep the replica honest; --self-test regression-tests both, because
breaking either one turns this gate into a rubber stamp:

  1. the word boundary is the page's, not whatever compiles. RXB in
     tools/language_patch.py uses `(?<![\\p{L}\\p{N}])` / `(?![\\p{L}\\p{N}])`:
     letters and digits. `[^\\W_]` is that class in Python's re. Never write a
     doubled backslash there - inside a raw string `\\\\w` means "a literal
     backslash or the letter w", so the replica refused words that follow a
     backslash and rewrote letters inside words ('mayo' -> 'ma and o').
  2. an uppercase literal is covered by dictionary evidence, not by casing. The
     vocabulary is compared folded, so an ALL-CAPS button label ('RETAR') is
     caught when the table only ever stored the lowercase word ("retar por
     nombre"). A case-sensitive scan let a shipped RETAR through.

Dynamic data (player names, creature names, POOL questions/explanations) is
content, not chrome, and stays out. Every remaining candidate must translate to
English with no leftovers, or be listed in ALLOW with a reason. Exit 1 on any
uncovered literal so a build step or CI can fail fast.

Usage: python3 tools/check_i18n.py [--html demo/ccarf-arena-demo.html]
                                  [--dic tools/i18n.json]
       python3 tools/check_i18n.py --self-test
"""

import json
import os
import re
import sys
from html import unescape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML_POR_DEFECTO = os.path.join(ROOT, 'demo', 'ccarf-arena-demo.html')
DICC_POR_DEFECTO = os.path.join(ROOT, 'tools', 'i18n.json')

# intentional leftovers (normalised candidate -> reason)
ALLOW = {
    'español': 'language switch label: the name of the language itself',
    'inglés': 'language switch label: the name of the language itself',
    'en': 'language switch label: the name of the language itself',
    'es': 'language switch label: the name of the language itself',
    'https://mi-canal': 'example URL in a placeholder: an address is not copy',
}

# same word in Spanish and English: surviving the translation is not a leftover.
# Looked up folded (see es_compartida) so 'chrome://...', 'Arena' and 'exp' are
# not reported for a 'Chrome'/'arena'/'EXP' entry - but an ALL-CAPS leftover
# ('RETAR') is painted chrome and only an ALL-CAPS entry may cover it, otherwise
# the lowercase logic token 'retar' below would hide a real Spanish button.
SHARED = {
    'no', 'No', 'rival', 'plaza', 'Kingdom', 'Anthropic', 'WebGL', 'ERROR',
    'CCAR', 'flashcards', 'claudes', 'claude', 'AVATAR', 'Avatar', 'avatar',
    'hardware', 'Shift', 'Esc', 'zoom', 'pvp', 'UTC',
    # protocol tokens and class names that live next to render sinks but are
    # never painted: the socket's verbs and the HUD line's CSS state
    'retoNo', 'vacio',
    # proper nouns the game keeps
    'Chrome', 'Edge', 'remoto',
    # brand and technology names identical in both views
    'Safari', 'JavaScript', 'javascript',
    # acronyms and words identical in Spanish and English (startup-gate copy)
    'RPG', 'arena', 'virtual', 'QR',
    # identity-valued keys (dict translates them to themselves)
    'RIVAL', 'EXP',
    # state names of the duel/selection logic, never rendered as copy
    'gana', 'pierde', 'muerte', 'escapa', 'reto', 'ronda', 'retar', 'induell',
    # notebook panel token (#38): DOM id, data-attribute and class fragment,
    # never painted - the copy around it ('sin repasar', the link text) is
    # translated, and the runtime translator already leaves the attribute alone
    'repaso',
    # discovery search-panel token: DOM ids #busca/#buscaN/#buscaOk/#buscaNo,
    # never rendered as copy. The literals only appear as $('busca') and inside
    # the ^-joined windows; every painted word around them ('busca tu primera
    # criatura') is its own literal and is translated.
    'busca',
}

# Spanish-only words that the dictionary does not exercise by itself; grows via
# scan evidence, never speculatively
EXTRA_ES_TOKENS = set()

WORD_RE = re.compile(r'[\wáéíóúüñÁÉÍÓÚÜÑ]+', re.UNICODE)
ACCENT_RE = re.compile(r'[áéíóúüñÁÉÍÓÚÜÑ¿¡]', re.UNICODE)

# the live rule (see the module docstring): a dictionary word only matches when
# the character on each side is neither a letter nor a digit. `[^\W_]` is
# `\p{L}\p{N}` in Python's re; underscore is not part of the page's class.
BORDE_IZQ = r'(?<![^\W_])'
BORDE_DER = r'(?![^\W_])'

SINK_RE = re.compile(
    r'(?:\.(?:innerHTML|textContent|title|placeholder|ariaLabel)\s*=|'
    r'insertAdjacentHTML\s*\(|\btoast2?\s*\(|\bconfirmar\s*\(|'
    r'(?:const|let)\s+\w+\s*=\s*\{)'
)
WINDOW = 600
STR_RE = re.compile(
    r"'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|`(?:\\.|[^`\\])*`"
)


def construir_tr(dicc):
    """The two passes of the live translator: phrase table plus word fallback."""
    con_espacio = sorted([k for k in dicc if ' ' in k], key=len, reverse=True)
    sueltas = sorted([k for k in dicc if ' ' not in k], key=len, reverse=True)
    rxa = re.compile('|'.join(re.escape(k) for k in con_espacio)) if con_espacio else None
    rxb = (re.compile(BORDE_IZQ + '(?:' + '|'.join(re.escape(k) for k in sueltas) + ')'
                      + BORDE_DER, re.UNICODE)) if sueltas else None
    return rxa, rxb


def hacer_tr(dicc):
    """tr() and tr_nodo(), the same two entry points the page has."""
    rxa, rxb = construir_tr(dicc)

    def tr(txt):
        out = txt
        if rxa:
            out = rxa.sub(lambda m: dicc.get(m.group(0), m.group(0)), out)
        if rxb:
            out = rxb.sub(lambda m: dicc.get(m.group(0), m.group(0)), out)
        return out

    def tr_nodo(txt):
        # same _texto logic of the live translator, padding included
        if not txt:
            return txt
        pad = ' ' + txt + ' '
        res = tr(pad)
        if res == pad:
            novo = txt
        else:
            novo = res[1:]
            if novo.endswith(' '):
                novo = novo[:-1]
        if novo == txt and txt in dicc:
            novo = dicc[txt]
        return novo

    return tr, tr_nodo


SHARED_FOLD = {w.lower() for w in SHARED}


def es_compartida(w):
    """True when w is a word that reads the same in Spanish and in English."""
    if w in SHARED:
        return True
    if len(w) > 1 and w.upper() == w:
        # an ALL-CAPS token is a painted label: it needs its own ALL-CAPS entry,
        # a lowercase state name ('retar', 'exp') must not silence it
        return False
    return w.lower() in SHARED_FOLD


def vocab_de(dicc):
    """The words the table is able to say, folded to lowercase.

    Folding is the point: the table stores sentence-case phrases ("retar por
    nombre") while the chrome paints ALL-CAPS labels ("RETAR"). A case-sensitive
    set considered that literal unknown, so it never reached the leftover scan
    and the English view shipped a Spanish button.
    """
    vocab = set()
    for k in dicc:
        vocab.update(w.lower() for w in WORD_RE.findall(k))
    vocab.update(w.lower() for w in EXTRA_ES_TOKENS)
    return vocab


def restos_de(res, toks_orig, vocab):
    """Words of the translated text that were already there and stay Spanish."""
    extra = {w.lower() for w in EXTRA_ES_TOKENS}
    restos = set()
    for w in WORD_RE.findall(res):
        if w not in toks_orig or es_compartida(w):
            continue
        if any(ch.isdigit() for ch in w):
            continue
        wl = w.lower()
        if wl not in vocab:
            continue
        # single letters only count when the scan itself asked for them
        if len(w) > 1 or wl in extra:
            restos.add(w)
    return sorted(restos)


def normalizar(s):
    return re.sub(r'[ \t\n\r]+', ' ', unescape(s)).strip()


def extraer(html_part, js_part):
    candidatos = {}
    for m in re.finditer(r'(?:title|placeholder|aria-label)="([^"]*)"', html_part):
        candidatos.setdefault(normalizar(m.group(1)), 'atributo estatico')
    for t in re.split(r'<[^>]+>', html_part):
        n = normalizar(t)
        if n:
            candidatos.setdefault(n, 'texto estatico')
    for m in SINK_RE.finditer(js_part):
        ventana = js_part[m.start():m.end() + WINDOW]
        lits, seps = [], []
        ultimo = None
        for lit in STR_RE.finditer(ventana):
            if ultimo is None:
                seps.append('')
            else:
                hueco = ventana[ultimo:lit.start()]
                seps.append('^' if re.search(r'\w', hueco) or '(' in hueco else '')
            lits.append(lit.group(0)[1:-1])
            ultimo = lit.end()
        for s in lits:
            candidatos.setdefault(normalizar(s), 'js')
        if len(lits) > 1:
            # pieces joined by pure string concatenation (+/adjacency, no code in
            # between) form one runtime string; anything else gets a separator
            unido = ''.join(s + l for s, l in zip(seps, lits))
            candidatos.setdefault(normalizar(unido), 'js (concatenado)')
    return candidatos


def partir_html(html):
    """(html_part, js_part without the POOL and DICC content spans)."""
    partes, pos = [], 0
    for m in re.finditer(r'<script[^>]*>.*?</script>|<style[^>]*>.*?</style>', html, re.S):
        partes.append(('html', html[pos:m.start()]))
        partes.append(('js', m.group(0)))
        pos = m.end()
    partes.append(('html', html[pos:]))
    html_part = ''.join(p for t, p in partes if t == 'html')
    js_part = ''.join(p for t, p in partes if t == 'js')

    # content spans: the question bank and the dictionary itself stay out of the check
    excluidos = []
    for marca, sentencia in (('const POOL', '];'), ('const DICC', '};')):
        ini = js_part.find(marca)
        if ini >= 0:
            fin = js_part.find(sentencia, ini)
            if fin > ini:
                excluidos.append((ini, fin + len(sentencia)))
    cortes, idx = [], 0
    for a, b in sorted(excluidos):
        cortes.append(js_part[idx:a])
        idx = b
    cortes.append(js_part[idx:])
    return html_part, ''.join(cortes)


def analizar_candidato(cand, tr_nodo, vocab):
    """(translated text, leftover words) for one candidate; (None, []) if allowed."""
    if cand in ALLOW or len(cand) < 2:
        return None, []
    toks_orig = set(WORD_RE.findall(cand))
    res = tr_nodo(cand)
    return res, restos_de(res, toks_orig, vocab)


def revisar(html, dicc):
    """(candidatos, fallos) for a built page and a dictionary, both in memory."""
    _, tr_nodo = hacer_tr(dicc)
    vocab = vocab_de(dicc)
    html_part, js_part = partir_html(html)
    candidatos = extraer(html_part, js_part)

    fallos = []
    # no skip: unaccented and untranslated candidates go through the same
    # leftover scan (they are exactly the "tu codigo of player" bug class)
    for cand, origen in sorted(candidatos.items()):
        res, restos = analizar_candidato(cand, tr_nodo, vocab)
        if res is None:
            continue
        if restos or ACCENT_RE.search(res):
            fallos.append((cand, origen, res, restos))
    return candidatos, fallos


def tr_de_referencia(dicc):
    """The live RXB rule implemented the slow, explicit way, as an oracle.

    The replica compiles one alternation once; this walks the string and asks
    `str.isalnum()` whether a boundary holds - letters and digits, exactly the
    `\\p{L}`/`\\p{N}` the page matches on. If the two ever disagree, the replica
    has stopped modelling the translator and its verdicts mean nothing.
    """
    multi = sorted((k for k in dicc if ' ' in k), key=len, reverse=True)
    sueltas = sorted((k for k in dicc if ' ' not in k), key=len, reverse=True)

    def aplicar(txt):
        for k in multi:
            if k in txt:
                txt = txt.replace(k, dicc[k])
        salida, i, n = [], 0, len(txt)
        while i < n:
            for k in sueltas:
                if not txt.startswith(k, i):
                    continue
                fin = i + len(k)
                antes = i == 0 or not txt[i - 1].isalnum()
                despues = fin >= n or not txt[fin].isalnum()
                if antes and despues:
                    salida.append(dicc[k])
                    i = fin
                    break
            else:
                salida.append(txt[i])
                i += 1
        return ''.join(salida)

    return aplicar


# probes that tell the page's rule apart from the two broken ones: letters
# inside a word, words glued to a 'w', words after a backslash, ALL-CAPS labels
SONDAS = [
    'mayo', 'arroyo', 'rayo', 'el y la', 'y', 'la y', 'y la',
    'wy', 'w y', 'show y ahora', 'x\\y', 'a\\b y',
    'retar a otro', 'RETAR', 'RETAR por nombre', 'retar por nombre',
]


def valor_de(argv, bandera):
    return argv[argv.index(bandera) + 1] if bandera in argv else None


def self_test(argv):
    """Prove both blind spots stay shut, on the real page and the real table."""
    html_path = valor_de(argv, '--html') or HTML_POR_DEFECTO
    dic_path = valor_de(argv, '--dic') or DICC_POR_DEFECTO
    html = open(html_path, encoding='utf-8').read()
    dicc = json.load(open(dic_path, encoding='utf-8'))

    fallos = []

    def check(nombre, cond, detalle=''):
        if cond:
            print('  ok    %s' % nombre)
        else:
            print('  FALLO %s%s' % (nombre, ('  ' + detalle) if detalle else ''))
            fallos.append(nombre)

    print('check_i18n --self-test')

    # 1. the replica is the rule the page runs
    _, tr_nodo = hacer_tr(dicc)
    ref = tr_de_referencia(dicc)
    desacuerdos = [s for s in SONDAS if tr_nodo(s) != ref(s)]
    check('replica == live word-boundary rule (%d probes)' % len(SONDAS),
          not desacuerdos, 'desacuerdos: %r' % desacuerdos[:4])

    # 2. both directions of that boundary as behaviour, not as pattern text
    check('a letter inside a word is not a dictionary hit (mayo)',
          'and' not in tr_nodo('mayo'), repr(tr_nodo('mayo')))
    check('a word after a backslash is still a hit (x\\y)',
          tr_nodo('x\\y') == 'x\\and', repr(tr_nodo('x\\y')))

    # 3. uppercase literals are caught by lowercase dictionary evidence
    sin_retar = {k: v for k, v in dicc.items() if k != 'RETAR'}
    res, restos = analizar_candidato('RETAR', hacer_tr(sin_retar)[1], vocab_de(sin_retar))
    check('an untranslated ALL-CAPS literal is flagged (RETAR)',
          restos == ['RETAR'], 'tr => %r restos %r' % (res, restos))
    res, restos = analizar_candidato('RETAR', tr_nodo, vocab_de(dicc))
    check('the same literal is covered once the table has the key',
          restos == [] and res == 'CHALLENGE', 'tr => %r restos %r' % (res, restos))

    # 4. the intentional leftovers still behave
    vocab = vocab_de(dicc)
    malos = []
    for c in ALLOW:
        res, restos = analizar_candidato(c, tr_nodo, vocab)
        if res is not None or restos:
            malos.append(c)
    for c in ['RIVAL', 'EXP', 'retoNo', 'Shift', 'no',
              'chrome', 'Arena', 'exp']:   # case variants of a SHARED entry
        if restos_de(c, set(WORD_RE.findall(c)), vocab):
            malos.append(c)
    check('ALLOW/SHARED entries are not reported', not malos, repr(malos))

    # 5. the whole page: intact table passes, the mutated one names RETAR only
    candidatos, fallos_pagina = revisar(html, dicc)
    check('intact page is fully covered (%d literales)' % len(candidatos),
          not fallos_pagina, repr(fallos_pagina[:3]))
    _, fallos_mut = revisar(html, sin_retar)
    nombres = [f[0] for f in fallos_mut]
    check('mutation (no "RETAR" key) fails on the RETAR literal and nothing else',
          nombres == ['RETAR'], repr(nombres[:6]))

    if fallos:
        print('check_i18n --self-test: %d FALLOS' % len(fallos))
        return 1
    print('check_i18n --self-test: OK')
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if '--self-test' in argv:
        return self_test(argv)
    html_path = valor_de(argv, '--html') or HTML_POR_DEFECTO
    dic_path = valor_de(argv, '--dic') or DICC_POR_DEFECTO
    html = open(html_path, encoding='utf-8').read()
    dicc = json.load(open(dic_path, encoding='utf-8'))

    candidatos, fallos = revisar(html, dicc)

    if fallos:
        print('check_i18n: %d textos sin cobertura completa en %s'
              % (len(fallos), os.path.relpath(dic_path, ROOT)))
        for cand, origen, res, restos in fallos:
            print('  [%s] %r' % (origen, cand))
            print('       tr => %r   restos: %s' % (res, ', '.join(restos) or '(acentos)'))
        return 1
    print('check_i18n: OK (%d claves en el diccionario, %d literales revisados)'
          % (len(dicc), len(candidatos)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
