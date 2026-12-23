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

Dynamic data (player names, creature names, POOL questions/explanations) is
content, not chrome, and stays out. Every remaining candidate must translate to
English with no leftovers, or be listed in ALLOW with a reason. Exit 1 on any
uncovered literal so a build step or CI can fail fast.

Usage: python3 tools/check_i18n.py [--html demo/ccarf-arena-demo.html]
"""

import json
import os
import re
import sys
from html import unescape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# intentional leftovers (normalised candidate -> reason)
ALLOW = {
    'español': 'language switch label: the name of the language itself',
    'inglés': 'language switch label: the name of the language itself',
    'en': 'language switch label: the name of the language itself',
    'es': 'language switch label: the name of the language itself',
    'https://mi-canal': 'example URL in a placeholder: an address is not copy',
}

# same word in Spanish and English: surviving the translation is not a leftover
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
}

# Spanish-only words that the dictionary does not exercise by itself; grows via
# scan evidence, never speculatively
EXTRA_ES_TOKENS = set()

WORD_RE = re.compile(r'[\wáéíóúüñÁÉÍÓÚÜÑ]+', re.UNICODE)
ACCENT_RE = re.compile(r'[áéíóúüñÁÉÍÓÚÜÑ¿¡]', re.UNICODE)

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
    con_espacio = sorted([k for k in dicc if ' ' in k], key=len, reverse=True)
    sueltas = sorted([k for k in dicc if ' ' not in k], key=len, reverse=True)
    rxa = re.compile('|'.join(re.escape(k) for k in con_espacio)) if con_espacio else None
    rxb = (re.compile(r'(?<![\w])(?:' + '|'.join(re.escape(k) for k in sueltas) + r')(?![\w])',
                      re.UNICODE)) if sueltas else None
    return rxa, rxb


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


def main():
    html_path = sys.argv[sys.argv.index('--html') + 1] if '--html' in sys.argv \
        else os.path.join(ROOT, 'demo', 'ccarf-arena-demo.html')
    html = open(html_path, encoding='utf-8').read()
    dicc = json.load(open(os.path.join(ROOT, 'tools', 'i18n.json'), encoding='utf-8'))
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

    vocab = set()
    for k in dicc:
        vocab.update(WORD_RE.findall(k))
    vocab.update(EXTRA_ES_TOKENS)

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
    js_no_pool = ''.join(cortes)

    candidatos = extraer(html_part, js_no_pool)

    fallos = []
    # no skip: unaccented and untranslated candidates go through the same
    # leftover scan (they are exactly the "tu codigo of player" bug class)
    for cand, origen in sorted(candidatos.items()):
        if cand in ALLOW or len(cand) < 2:
            continue
        toks_orig = set(WORD_RE.findall(cand))
        res = tr_nodo(cand)
        restos = sorted({w for w in WORD_RE.findall(res)
                         if w in toks_orig and w in vocab
                         and w not in SHARED
                         and not any(ch.isdigit() for ch in w)
                         and (len(w) > 1 or w in EXTRA_ES_TOKENS)})
        if restos or ACCENT_RE.search(res):
            fallos.append((cand, origen, res, restos))

    if fallos:
        print('check_i18n: %d textos sin cobertura completa en tools/i18n.json' % len(fallos))
        for cand, origen, res, restos in fallos:
            print('  [%s] %r' % (origen, cand))
            print('       tr => %r   restos: %s' % (res, ', '.join(restos) or '(acentos)'))
        return 1
    print('check_i18n: OK (%d claves en el diccionario, %d literales revisados)'
          % (len(dicc), len(candidatos)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
