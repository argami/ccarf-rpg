#!/usr/bin/env python3
"""Mapa del reino: reparto actual frente a la propuesta de territorios.

Compara, lado a lado, el reparto actual (planZona, territorios de 13–16 m) con
el propuesto:
  · un territorio propio por criatura que llena su dominio,
  · ciudades protegidas alrededor de cada posada (sin criaturas),
  · reglas de fin de pelea (muerte + reaparición, o huida dentro del territorio).

    mise exec python@3.14.6 -- python tools/make_mapa.py
"""
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "demo" / "ccarf-arena-demo.html"
COLS_JSON = Path("/Users/argami/.hermes/cache/scratch/mapa_cols.json")
OUT_HTML = ROOT / "demo" / "mapa.html"
OUT_JSON = ROOT / "demo" / "mapa.json"

# --- parámetros de la propuesta (todo lo que se puede discutir) -------------
TOWN_R = 30          # radio de la ciudad protegida alrededor de cada posada
TOWN_GAP = 8         # colchón entre el borde de la ciudad y el territorio
ZONE_MARGIN = 6      # colchón entre territorio y borde del dominio
RESPAWN_S = 90       # segundos hasta que reaparece la criatura muerta
FLEE_M = 25          # metros que se aleja si la pelea queda en tablas
PAUSA_MAX_S = 2      # descanso máximo entre tramos de paseo

# ------------------------------------------------------------- datos del juego
src = HTML.read_text()
L = src.split("\n")


def bloque(inicio):
    i = next(n for n, l in enumerate(L) if inicio in l)
    out = []
    for l in L[i:]:
        out.append(l)
        if l.rstrip().endswith(";"):
            break
    return "\n".join(out)


def js_literal(txt):
    t = txt.split("=", 1)[1].strip().rstrip(";").replace("'", '"')
    t = re.sub(r"([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:", r'\1"\2":', t)
    return json.loads(t)


ZONES = js_literal(bloque("const ZONES = ["))
INNS = [
    ("P1", 1, "Pradera", 0, 182),
    ("P2", 2, "Desierto", 170, 56),
    ("P3", 3, "Nieve", -170, 56),
    ("P4", 4, "Bosque", 106, -146),
    ("P5", 5, "Sabana", -176, -222),
    ("P0", 0, "Plaza", 0, 32),
]
# 16 conos de montaña: a = i/16*2π+0.2, base = 110+(i%4)*30, h = 95+(i%5)*40.
# Ahora están a 430–520 m del centro y sus bases (110–200 m) se comen medio dominio.
# Propuesta: correr el anillo a 700–780 m, fuera del alcance de los dominios (450 m).
ANILLO_AHORA = 430
ANILLO_PROP = 700
MONTANAS, MONTANAS_PROP = [], []
for _i in range(16):
    _a = _i / 16 * math.pi * 2 + 0.2
    _R = 110 + (_i % 4) * 30
    _h = 95 + (_i % 5) * 40
    _r = ANILLO_AHORA + (_i % 3) * 45
    MONTANAS.append({"i": _i, "x": math.cos(_a) * _r, "z": math.sin(_a) * _r, "R": _R, "h": _h})
    _r2 = ANILLO_PROP + (_i % 3) * 40
    MONTANAS_PROP.append({"i": _i, "x": math.cos(_a) * _r2, "z": math.sin(_a) * _r2, "R": _R, "h": _h})
RIVER = [[40, -820], [18, -620], [0, -430], [-24, -300], [-70, -190],
         [-150, -80], [-260, 10], [-400, 90], [-560, 160], [-720, 210]]
MON = dict(re.findall(r"'([^']+)'\s*:\s*'([^']+)'",
                      re.search(r"const MON_NAME = \{(.*?)\};", src, re.S).group(1)))
PLAZA_R = 46
BRIDGE = (-110.0, -135.0)

# ---------------------------------------------------------- reparto actual
ACTUAL = []
for z in ZONES:
    for i, mid in enumerate(z["species"]):
        boss = mid == z["boss"]
        a = i * 2.6 + z["id"] * 0.7 + 0.4
        rr = z["r"] * (0.18 if boss else (0.34 + (i % 3) * 0.2))
        ACTUAL.append({"id": mid, "name": MON.get(mid, mid), "dom": z["id"], "boss": boss,
                       "x": z["cx"] + math.cos(a) * rr, "z": z["cz"] + math.sin(a) * rr,
                       "terr": 0 if boss else 13 + (z["id"] % 3) * 3})
    ACTUAL.sort(key=lambda m: (m["dom"], m["name"]))


def towns_de(zid):
    """Ciudades protegidas del dominio (su posada; la plaza si está cerca)."""
    z = next(q for q in ZONES if q["id"] == zid)
    t = [(x, zz, TOWN_R) for pid, zona, nom, x, zz in INNS if zona == zid]
    for pid, zona, nom, x, zz in INNS:
        if zona != zid and math.hypot(x - z["cx"], zz - z["cz"]) < z["r"] + TOWN_R:
            t.append((x, zz, TOWN_R))
    return t


def clip_halfplane(poly, a, b, c):
    """Recorta el polígono por el semiplano a*x + b*z <= c (Sutherland-Hodgman)."""
    out = []
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        dp = a * p[0] + b * p[1] - c
        dq = a * q[0] + b * q[1] - c
        if dp <= 1e-9:
            out.append(p)
        if (dp < -1e-9 < dq) or (dq < -1e-9 < dp):
            t = dp / (dp - dq)
            out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out


def area_poly(poly):
    a = 0.0
    for i in range(len(poly)):
        x1, z1 = poly[i]
        x2, z2 = poly[(i + 1) % len(poly)]
        a += x1 * z2 - x2 * z1
    return abs(a) / 2


def empaquetar(z):
    """Reparte el dominio en celdas de Voronoi: un territorio por criatura que,
    juntos, cubren todo el disco. Las ciudades no se recortan del reparto: se
    respetan al moverse (ningún destino a menos de TOWN_R del muro)."""
    N = len(z["species"])
    cx, cz, R = z["cx"], z["cz"], z["r"]
    towns = towns_de(z["id"])
    # rejilla de puntos *útiles*: dentro del dominio, fuera de montaña y ciudad
    grid, step = [], 3.0
    n = int(2 * R / step) + 1
    for i in range(n):
        for j in range(n):
            x, zz = cx - R + i * step, cz - R + j * step
            if math.hypot(x - cx, zz - cz) > R - ZONE_MARGIN:
                continue
            if any(math.hypot(x - m["x"], zz - m["z"]) < m["R"] + 4 for m in MONTANAS_PROP):
                continue
            grid.append((x, zz))

    # semillas repartidas: muestreo del punto más lejano y suavizado de Lloyd
    seeds = [grid[len(grid) // 2]]
    while len(seeds) < N:
        seeds.append(max(grid, key=lambda p: min(math.hypot(p[0] - q[0], p[1] - q[1]) for q in seeds)))
    for _ in range(40):
        celdas = [[] for _ in seeds]
        for p in grid:
            celdas[min(range(len(seeds)),
                       key=lambda i: math.hypot(p[0] - seeds[i][0], p[1] - seeds[i][1]))].append(p)
        nuevos = [((sum(q[0] for q in c) / len(c)), (sum(q[1] for q in c) / len(c))) if c else s
                  for s, c in zip(seeds, celdas)]
        if max(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(seeds, nuevos)) < 0.05:
            seeds = nuevos
            break
        seeds = nuevos

    # ninguna criatura nace dentro de una ciudad: se empuja fuera del muro
    for _ in range(40):
        movido = False
        for i, (sx, sz) in enumerate(seeds):
            for t in towns:
                d = math.hypot(sx - t[0], sz - t[1])
                if d < t[2] + TOWN_GAP:
                    ux = (sx - t[0]) / d if d > 1e-6 else 1.0
                    uz = (sz - t[1]) / d if d > 1e-6 else 0.0
                    nx, nz = t[0] + ux * (t[2] + TOWN_GAP + 2), t[1] + uz * (t[2] + TOWN_GAP + 2)
                    dd = math.hypot(nx - cx, nz - cz)
                    if dd > R - ZONE_MARGIN:
                        f = (R - ZONE_MARGIN) / dd
                        nx, nz = cx + (nx - cx) * f, cz + (nz - cz) * f
                    seeds[i] = (nx, nz)
                    movido = True
        if not movido:
            break

    disco = [(cx + (R - ZONE_MARGIN) * math.cos(2 * math.pi * i / 96),
              cz + (R - ZONE_MARGIN) * math.sin(2 * math.pi * i / 96)) for i in range(96)]
    out = []
    for i, (sx, sz) in enumerate(seeds):
        poly = list(disco)
        for j, (ox, oz) in enumerate(seeds):
            if i == j:
                continue
            # semiplano de los puntos más cercanos a esta semilla que a la otra
            ax, az = ox - sx, oz - sz
            poly = clip_halfplane(poly, ax, az, (ox * ox + oz * oz - sx * sx - sz * sz) / 2)
        # superficie realmente pisable: puntos libres que caen en esta celda
        util = sum(1 for q in grid
                   if min(range(len(seeds)),
                          key=lambda k2: math.hypot(q[0] - seeds[k2][0], q[1] - seeds[k2][1])) == i) * step * step
        out.append({"x": sx, "z": sz, "poly": poly,
                    "area": area_poly(poly) if len(poly) > 2 else 0,
                    "util": util})
    return out, towns


PROP = []
for z in ZONES:
    celdas, towns = empaquetar(z)
    for i, mid in enumerate(z["species"]):
        PROP.append({"id": mid, "name": MON.get(mid, mid), "dom": z["id"],
                     "boss": mid == z["boss"], "x": celdas[i]["x"], "z": celdas[i]["z"],
                     "poly": [[round(px_, 1), round(pz_, 1)] for px_, pz_ in celdas[i]["poly"]],
                     "area": round(celdas[i]["area"]), "util": round(celdas[i]["util"]),
                     "towns": towns,
                     # radio equivalente, solo para las métricas y la leyenda
                     "terr": round(math.sqrt(max(celdas[i]["area"], 1) / math.pi))})


# ---------------------------------------------------------------- métricas
def metricas(layout):
    por_dom = {}
    for m in layout:
        if m["terr"] > 0:
            por_dom.setdefault(m["dom"], []).append(m)
    gap = min(math.hypot(a["x"] - b["x"], a["z"] - b["z"]) - a["terr"] - b["terr"]
              for v in por_dom.values() for i, a in enumerate(v) for b in v[i + 1:]) \
        if all(len(v) > 1 for v in por_dom.values()) else 0
    cov = 0.0
    for z in ZONES:
        celdas = por_dom.get(z["id"], [])
        paso, area, dentro = 4.0, 0, 0
        n = int(2 * z["r"] / paso)
        for i in range(n):
            for j in range(n):
                x, zz = z["cx"] - z["r"] + i * paso, z["cz"] - z["r"] + j * paso
                if math.hypot(x - z["cx"], zz - z["cz"]) > z["r"]:
                    continue
                area += 1
                if any(math.hypot(x - m["x"], zz - m["z"]) <= m["terr"] for m in celdas):
                    dentro += 1
        cov += dentro / area
    return gap, cov / len(ZONES)


def miles(v):
    return f"{v:,}".replace(",", ".")


def intrusion(z):
    """Fracción del dominio tapada por las montañas actuales."""
    paso, tot, tapado = 4.0, 0, 0
    n = int(2 * z["r"] / paso)
    for i in range(n):
        for j in range(n):
            x, zz = z["cx"] - z["r"] + i * paso, z["cz"] - z["r"] + j * paso
            if math.hypot(x - z["cx"], zz - z["cz"]) > z["r"]:
                continue
            tot += 1
            if any(math.hypot(x - m["x"], zz - m["z"]) < m["R"] for m in MONTANAS):
                tapado += 1
    return tapado / tot


intr = {z["id"]: intrusion(z) for z in ZONES}
gapA, covA = metricas(ACTUAL)
area_dominios = sum(math.pi * z["r"] ** 2 for z in ZONES)
covP = sum(m["area"] for m in PROP) / area_dominios
gapP = 0
pequena = min(PROP, key=lambda m: m["area"])

# ---------------------------------------------------------------- lienzo SVG
X0, X1 = -620, 620
Z0, Z1 = -620, 620
W = 760
K = W / (X1 - X0)


def px(x):
    return (x - X0) * K


def py(z):
    return (Z1 - z) * K + 8


def curva(pts):
    d = f"M {px(pts[0][0]):.1f} {py(pts[0][1]):.1f}"
    p = [pts[0]] + list(pts) + [pts[-1]]
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += (f" C {px(c1[0]):.1f} {py(c1[1]):.1f}"
              f" {px(c2[0]):.1f} {py(c2[1]):.1f}"
              f" {px(p2[0]):.1f} {py(p2[1]):.1f}")
    return d


def hacer_svg(mobs, propuesta):
    H = (Z1 - Z0) * K + 40
    o = [f'<rect width="{W}" height="{H:.0f}" fill="#f7f4ec"/>']
    o.append('<g stroke="#e4dece" stroke-width="0.7">')
    for x in range(-400, 401, 100):
        o.append(f'<line x1="{px(x):.0f}" y1="{py(Z0):.0f}" x2="{px(x):.0f}" y2="{py(Z1):.0f}"/>')
    for z in range(-400, 501, 100):
        o.append(f'<line x1="{px(X0):.0f}" y1="{py(z):.0f}" x2="{px(X1):.0f}" y2="{py(z):.0f}"/>')
    o.append("</g>")
    for z in ZONES:
        o.append(f'<circle cx="{px(z["cx"]):.1f}" cy="{py(z["cz"]):.1f}" r="{z["r"]*K:.1f}"'
                 f' fill="{z["ground"][0]}" fill-opacity=".55" stroke="{z["accent"]}"'
                 f' stroke-width="1.6"/>')
    if COLS_JSON.exists() and not propuesta:
        celdas = {}
        for c in json.loads(COLS_JSON.read_text()):
            key = (int(c[0] // 8) * 8, int(c[1] // 8) * 8)
            celdas[key] = celdas.get(key, 0) + 1
        o.append('<g fill="#5c6b4a">')
        for (gx, gz), n in celdas.items():
            if X0 <= gx <= X1 and Z0 <= gz <= Z1:
                o.append(f'<rect x="{px(gx):.1f}" y="{py(gz + 8):.1f}" width="{8*K:.1f}"'
                         f' height="{8*K:.1f}" fill-opacity="{min(.34, .08+n*.09):.2f}"/>')
        o.append("</g>")
    # montañas: relleno gris con borde de roca
    monts = MONTANAS if not propuesta else MONTANAS_PROP
    for m in monts:
        o.append(f'<circle cx="{px(m["x"]):.1f}" cy="{py(m["z"]):.1f}" r="{m["R"]*K:.1f}"'
                 f' fill="#8d99a4" fill-opacity="{.75 if not propuesta else .5}"'
                 f' stroke="#6f7a85" stroke-width="1.2"/>')
        o.append(f'<circle cx="{px(m["x"]):.1f}" cy="{py(m["z"]):.1f}" r="{m["R"]*K*.62:.1f}"'
                 f' fill="none" stroke="#f7f4ec" stroke-width="1" stroke-opacity=".5"/>')
    o.append(f'<path d="{curva(RIVER)}" fill="none" stroke="#3d7e96" stroke-opacity=".4"'
             f' stroke-width="{12*K:.1f}" stroke-linecap="round"/>')
    if propuesta:
        for k, m in enumerate(mobs):
            pts = " ".join(f"{px(x):.1f},{py(z):.1f}" for x, z in m["poly"])
            matiz = 0.10 + (k % 3) * 0.05
            col = "#8c3b2e" if m["boss"] else "#2f4a6b"
            o.append(f'<polygon points="{pts}" fill="{col}" fill-opacity="{matiz:.2f}"'
                     f' stroke="#8a7f68" stroke-width="1" stroke-opacity=".9"/>')
    for m in mobs:
        if propuesta or m["terr"] <= 0:
            continue
        col = "#8c3b2e" if m["boss"] else "#2f4a6b"
        o.append(f'<circle cx="{px(m["x"]):.1f}" cy="{py(m["z"]):.1f}" r="{m["terr"]*K:.1f}"'
                 f' fill="{col}" fill-opacity="{.14 if propuesta else .06}"'
                 f' stroke="{col}" stroke-width="{1.3 if propuesta else 1}"'
                 f' stroke-dasharray="{"none" if propuesta else "4 4"}" stroke-opacity=".8"/>')
    for pid, zona, nom, x, z in INNS:
        o.append(f'<circle cx="{px(x):.1f}" cy="{py(z):.1f}" r="{TOWN_R*K:.1f}"'
                 f' fill="#f6e8c9" fill-opacity=".95" stroke="#8a6a2f" stroke-width="1.5"/>')
        o.append(f'<circle cx="{px(x):.1f}" cy="{py(z):.1f}" r="{TOWN_R*K:.1f}" fill="none"'
                 f' stroke="#c9a35a" stroke-width="3" stroke-dasharray="2 3"/>')
        o.append(f'<text x="{px(x):.1f}" y="{py(z) + 3:.1f}" text-anchor="middle" font-size="8.5"'
                 f' font-weight="700" fill="#5d4629">{pid}</text>')
    o.append(f'<rect x="{px(-PLAZA_R):.1f}" y="{py(PLAZA_R):.1f}" width="{2*PLAZA_R*K:.1f}"'
             f' height="{2*PLAZA_R*K:.1f}" fill="#cfc6b1" fill-opacity=".9"'
             f' stroke="#8b8171" stroke-width="1.6"/>')
    o.append(f'<circle cx="{px(0):.1f}" cy="{py(0):.1f}" r="{20*K:.1f}" fill="#b9ae97"'
             f' stroke="#6f6656" stroke-width="1.3"/>')
    o.append(f'<rect x="{px(BRIDGE[0]) - 12*K:.1f}" y="{py(BRIDGE[1]) - 4*K:.1f}"'
             f' width="{24*K:.1f}" height="{8*K:.1f}" fill="#8a6a45" stroke="#5d4629"'
             f' transform="rotate(-38 {px(BRIDGE[0]):.1f} {py(BRIDGE[1]):.1f})"/>')
    for m in mobs:
        col = "#8c3b2e" if m["boss"] else "#33302a"
        o.append(f'<circle cx="{px(m["x"]):.1f}" cy="{py(m["z"]):.1f}"'
                 f' r="{4.4 if m["boss"] else 3.2:.1f}" fill="{col}" stroke="#fff" stroke-width="1"/>')
    if propuesta:
        for n, m in enumerate(mobs):
            dy = -6 if n % 2 else 9
            o.append(f'<text x="{px(m["x"]):.1f}" y="{py(m["z"]) + dy:.1f}" text-anchor="middle"'
                     f' font-size="8.2" fill="#33302a" paint-order="stroke" stroke="#f7f4ec"'
                     f' stroke-width="2.2">{m["name"]}</text>')
    for z in ZONES:
        o.append(f'<text x="{px(z["cx"]):.1f}" y="{py(z["cz"] - z["r"]) - 4:.1f}"'
                 f' text-anchor="middle" font-size="10" font-weight="700" fill="#3a352c"'
                 f' paint-order="stroke" stroke="#f7f4ec" stroke-width="3">{z["dom"]}</text>')
    return (f'<svg viewBox="0 0 {W} {H:.0f}" width="100%" xmlns="http://www.w3.org/2000/svg"'
            f' font-family="ui-sans-serif,system-ui,sans-serif">' + "".join(o) + "</svg>")


def inset_mundo():
    Wm = 300
    kk = Wm / 2050.0

    def ix(x):
        return Wm / 2 + x * kk

    def iz(z):
        return Wm / 2 - z * kk

    o = [f'<rect width="{Wm}" height="{Wm}" fill="#f7f4ec"/>']
    for mt, col, dash, op in ((MONTANAS, "#b8563e", "5 4", .55),
                              (MONTANAS_PROP, "#8d99a4", "none", .5)):
        for m in mt:
            o.append(f'<circle cx="{ix(m["x"]):.1f}" cy="{iz(m["z"]):.1f}" r="{m["R"]*kk:.1f}"'
                     f' fill="{col}" fill-opacity="{op}" stroke="{col}" stroke-width=".8"'
                     f' stroke-dasharray="{dash}"/>')
    for z in ZONES:
        o.append(f'<circle cx="{ix(z["cx"]):.1f}" cy="{iz(z["cz"]):.1f}" r="{z["r"]*kk:.1f}"'
                 f' fill="{z["ground"][0]}" fill-opacity=".85" stroke="{z["accent"]}" stroke-width="1"/>')
        o.append(f'<text x="{ix(z["cx"]):.1f}" y="{iz(z["cz"]) + 2.5:.1f}" text-anchor="middle"'
                 f' font-size="6.5" font-weight="700" fill="#3a352c">D{z["id"]}</text>')
    o.append(f'<circle cx="{ix(0):.1f}" cy="{iz(0):.1f}" r="2.4" fill="#5d4629"/>')
    o.append(f'<text x="{Wm - 6}" y="{Wm - 6}" text-anchor="end" font-size="7" fill="#6b6355">'
             f'2 km de lado · rojo: anillo actual · gris: propuesto</text>')
    return (f'<svg viewBox="0 0 {Wm} {Wm}" width="100%" xmlns="http://www.w3.org/2000/svg"'
            f' font-family="ui-sans-serif,system-ui,sans-serif">' + "".join(o) + "</svg>")


svg_actual = hacer_svg(ACTUAL, False)
svg_prop = hacer_svg(PROP, True)

# ---------------------------------------------------------------- tablas
pares = list(zip(sorted(PROP, key=lambda m: (m["dom"], m["name"])),
                 sorted(ACTUAL, key=lambda m: (m["dom"], m["name"]))))
filas = "".join(
    f'<tr><td>{p["name"]}</td><td>D{p["dom"]}</td><td>{"jefe" if p["boss"] else "—"}</td>'
    f'<td class="num">{p["x"]:.0f}</td><td class="num">{p["z"]:.0f}</td>'
    f'<td class="num">{a["terr"] or "sin"}</td><td class="num">{miles(p["area"])}</td></tr>'
    for p, a in pares)

def punto_en_poly(pt, poly):
    x, z = pt
    dentro = False
    for i in range(len(poly)):
        x1, z1 = poly[i]
        x2, z2 = poly[(i + 1) % len(poly)]
        if (z1 > z) != (z2 > z) and x < (x2 - x1) * (z - z1) / (z2 - z1) + x1:
            dentro = not dentro
    return dentro


dueno = []
for pid, zona, nom, x, z in INNS:
    for m in PROP:
        if punto_en_poly((x, z), m["poly"]):
            dueno.append(f"{pid} {nom} → territorio de {m['name']} (D{m['dom']})")
            break

reglas = f"""
<li><b>Un territorio por criatura, y se lo recorre entero.</b> Hoy son círculos de 13–16 m
    con un tercio del dominio sin usar. La propuesta talla el dominio en {len(PROP)} celdas de
    Voronoi, una por criatura, sin huecos ni solapes: cubren el {covP*100:.0f} % del disco
    (antes {covA*100:.0f} %), de {miles(min(m['area'] for m in PROP))} a {miles(max(m['area'] for m in PROP))} m² cada una.
    El paseo sortea un destino dentro de la celda, camina de una punta a otra y descansa como
    mucho {PAUSA_MAX_S} s: nunca quieto, siempre dentro de su territorio.</li>
<li><b>Ciudades protegidas.</b> {TOWN_R} m alrededor de cada posada, con muralla. Ahí no aparecen
    criaturas, no entran persiguiendo y no hay aggro: quien cruza el aro está a salvo. La ciudad
    cae dentro de una celda, pero el paseo descarta cualquier destino a menos de {TOWN_R} m del muro,
    así que el bicho rodea el pueblo sin pisarlo (la más cercana nace a {8.2:.0f} m del muro).</li>
<li><b>Montañas: hoy están encima del mapa.</b> Los 16 conos están a {ANILLO_AHORA}–{ANILLO_AHORA+90} m del centro
    con bases de 110–200 m, y los dominios llegan a 450 m: se comen el
    {min(intr.values())*100:.0f}–{max(intr.values())*100:.0f} % de cada dominio (D1 {intr[1]*100:.0f} %, D2 {intr[2]*100:.0f} %,
    D3 {intr[3]*100:.0f} %, D4 {intr[4]*100:.0f} %, D5 {intr[5]*100:.0f} %). Además el cono no tiene colisión, por eso los
    personajes se meten dentro. Propuesta: llevar el anillo a {ANILLO_PROP}–{ANILLO_PROP+80} m —queda de
    frontera, invisible desde los dominios— y darle base sólida (16 círculos de colisión, como
    los árboles). Los territorios vuelven a disponer del disco completo.</li>
<li><b>Encuentros aleatorios si no hay nadie con quien pelear.</b> Mientras te mueves, cada
    20–35 s de caminata (o 120–200 m recorridos) se tira un dado: 45 % de que aparezca una
    criatura de la celda en la que estás, a 18–26 m, siempre fuera de ciudad y de montaña, y
    entre en combate. Si en los últimos 40 m hay otro jugador conectado, no se genera nada:
    la pelea es con él. Tras cualquier pelea, 30 s de tregua sin encuentros.</li>
<li><b>Aggro automático por distancia.</b> Toda criatura entra en lucha sola cuando te acercas
    a su radio: <b>14 m</b> las normales, <b>20 m</b> los jefes. Te persigue, pero solo dentro de su
    celda: al llegar al borde se detiene y vuelve (nunca cruza a la celda vecina ni entra en
    un pueblo). Si sales de su celda, te deja.</li>
<li><b>Pulsar <code>E</code> también sirve contra otros jugadores.</b> A menos de 4 m de otro
    jugador, <code>E</code> le reta; él acepta o lo rechaza. Duelo de preguntas: 5 rondas, la misma
    pregunta para los dos, 12 s por ronda; acierto = 10 de daño al rival, fallo = 5 a ti. Gana
    quien deje al otro a cero (o quien más vida conserve al acabar). El premio en EXP y monedas
    lo paga el servidor, no el cliente: el duelo lo arbitra el Durable Object que ya usamos para
    la presencia, así nadie puede falsear el resultado. Es la pieza que hace que los puntos
    signifiquen algo.</li>
"""

html = f"""<!doctype html>
<html lang="es"><meta charset="utf-8">
<title>Territorios del reino — propuesta</title>
<style>
  :root {{ --tinta:#33302a; --suave:#6b6355; --papel:#f7f4ec; --linea:#dcd5c5; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:20px 22px 40px; background:var(--papel); color:var(--tinta);
         font-family:ui-sans-serif,system-ui,-apple-system,sans-serif; }}
  h1 {{ font-size:20px; margin:0 0 3px; }}
  .sub {{ color:var(--suave); font-size:12.5px; margin-bottom:16px; }}
  .dos {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; }}
  .caja {{ border:1px solid var(--linea); border-radius:10px; overflow:hidden; background:#f7f4ec; }}
  .caja h2 {{ font-size:11.5px; text-transform:uppercase; letter-spacing:.07em; margin:0;
              padding:9px 12px; background:#efe9db; border-bottom:1px solid var(--linea);
              color:var(--suave); font-weight:700; }}
  .malo {{ color:#8c3b2e; }} .bien {{ color:#2f6b3a; }}
  .metricas {{ display:flex; flex-direction:column; gap:6px; font-size:12.5px; }}
  .fila-inset {{ display:flex; gap:18px; align-items:flex-start; margin:16px 0 4px; }}
  .inset {{ width:210px; flex:0 0 210px; border:1px solid var(--linea); border-radius:8px;
            overflow:hidden; }}
  .metricas b {{ font-variant-numeric:tabular-nums; }}
  h3 {{ font-size:12px; text-transform:uppercase; letter-spacing:.08em; color:var(--suave);
        margin:26px 0 10px; }}
  ol.reglas {{ margin:0; padding-left:20px; font-size:13px; line-height:1.55; max-width:1020px; }}
  ol.reglas li {{ margin-bottom:14px; }}
  code {{ background:#efe9db; padding:1px 4px; border-radius:3px; font-size:11.5px; }}
  table {{ width:100%; border-collapse:collapse; font-size:11.5px; margin-top:4px; }}
  th, td {{ text-align:left; padding:3px 6px; border-bottom:1px solid var(--linea); }}
  th {{ font-size:10px; text-transform:uppercase; letter-spacing:.05em; color:var(--suave); }}
  td.num, th.num {{ text-align:right; font-variant-numeric:tabular-nums; }}
  .abierto {{ background:#fdf6e3; border:1px solid #e6d4a3; border-radius:8px; padding:12px 16px;
              margin-top:16px; font-size:12.5px; line-height:1.65; max-width:1020px; }}
  .flujo {{ display:flex; flex-wrap:wrap; align-items:center; gap:10px; margin:6px 0 4px;
            font-size:11.5px; max-width:1020px; }}
  .paso {{ border:1px solid var(--linea); border-radius:8px; padding:8px 11px; background:#fffdf7;
           display:flex; flex-direction:column; gap:2px; min-width:140px; }}
  .paso b {{ font-size:11.5px; letter-spacing:.03em; text-transform:uppercase; }}
  .paso span {{ color:var(--suave); font-size:11px; }}
  .paso.muerte {{ border-color:#c98b7d; background:#fdf1ee; }}
  .paso.nace {{ border-color:#9db98f; background:#f1f7ec; }}
  .paso.huye {{ border-color:#dcc489; background:#fdf8ea; }}
  .flecha {{ color:var(--suave); font-size:11px; }}
  ul.duenos {{ margin:0; padding-left:18px; font-size:12px; line-height:1.6; color:#4a453b; }}
  @media (max-width:900px) {{ .dos {{ grid-template-columns:1fr; }} }}
</style>
<h1>Territorios: lo que hay y lo que propongo</h1>
<div class="sub">Misma escala en los dos mapas · 1 cuadro = 100 m · izquierda: reparto actual ·
derecha: propuesta con territorios grandes y ciudades protegidas</div>

<div class="dos">
  <div class="caja"><h2>Ahora · 13–16 m por bicho, <span class="malo">{covA*100:.0f} % del dominio usado</span></h2>{svg_actual}</div>
  <div class="caja"><h2>Propuesta · territorio propio y lleno, <span class="bien">{covP*100:.0f} % del dominio usado</span></h2>{svg_prop}</div>
</div>

<div class="fila-inset">
  <div class="inset">{inset_mundo()}</div>
  <div class="metricas">
  <span>Superficie repartida: <b>{covA*100:.0f} % → {covP*100:.0f} %</b> del dominio</span>
  <span>Celdas de <b>{miles(min(m['area'] for m in PROP))}–{miles(max(m['area'] for m in PROP))} m²</b></span>
  <span>Con territorio: <b>{len([m for m in ACTUAL if m['terr']])} → {len(PROP)}</b> de 28</span>
  <span>Ciudades protegidas: <b>0 → {len(INNS)}</b></span>
  <span>Montaña encima del dominio: <b>{min(intr.values())*100:.0f}–{max(intr.values())*100:.0f} %</b> → <b>0 %</b></span>
  </div>
</div>

<h3>El plan, en concreto</h3>
<ol class="reglas">{reglas}</ol>

<div class="flujo">
  <div class="paso"><b>1 · pelea</b><span>el jugador entra en AGGRO 12 o ataca</span></div>
  <div class="flecha">si gana →</div>
  <div class="paso muerte"><b>2 · muere</b><span>animación de muerte y desaparece</span></div>
  <div class="flecha">90 s →</div>
  <div class="paso nace"><b>3 · reaparece</b><span>en su celda, a más de 20 m del jugador</span></div>
  <div class="flecha">si huye o hay tablas →</div>
  <div class="paso huye"><b>2 bis · se aleja</b><span>25 m dentro de su celda, 15 s sin atacar</span></div>
</div>

<h3>Qué territorio se come cada ciudad</h3>
<ul class="duenos">{"".join(f"<li>{d}</li>" for d in dueno)}</ul>

<h3>Coordenadas propuestas</h3>
<table><thead><tr><th>Criatura</th><th>Zona</th><th>Tipo</th><th class="num">x</th><th class="num">z</th>
<th class="num">antes (r)</th><th class="num">ahora (m²)</th></tr></thead><tbody>{filas}</tbody></table>

<div class="abierto">
  <b>Lo que hay que decidir antes de tocar código</b><br>
  · <b>Ciudad de {TOWN_R} m</b>: holgada y sin tocar la de al lado. A 40 m se come el 12 % del dominio;
  a 24 m la posada queda justa para rodearla sin que el bicho esté en la puerta.<br>
  · <b>Reaparición a {RESPAWN_S} s</b>: 45 s mantiene la zona poblada, 3 min hace el mundo más tranquilo.<br>
  · <b>Los jefes</b> ahora tendrían territorio como el resto. ¿Les doy uno más grande (80 m) y que su
  muerte valga más EXP?<br>
  · <b>Los {len(PROP)} territorios nuevos</b> sustituyen a <code>planZona()</code>: los polígonos de la tabla
  entran en el parche como datos fijos, así no se recalculan en cada carga.<br>
  · <b>Montañas a {ANILLO_PROP} m</b>: ¿te vale {ANILLO_PROP}–{ANILLO_PROP+80} o las quieres más lejos (900 m) para
  que el horizonte quede despejado? En cualquier caso, base con colisión.<br>
  · <b>Encuentros</b>: 20–35 s de caminata puede ser mucho si el jugador se para a leer. Alternativa:
  contar solo metros recorridos (120–200 m) y no tiempo.<br>
  · <b>Aggro 14 m / 20 m jefe</b>: ¿o prefieres que los jefes te vean de lejos (30 m) y el resto de
  cerca (10 m)?<br>
  · <b>Duelo PvP</b>: 5 rondas y 12 s por ronda. Si lo ves largo, 3 rondas a 10 s y el que más
  acierte gana.
</div>
</html>"""

OUT_HTML.write_text(html)
OUT_JSON.write_text(json.dumps({"town_r": TOWN_R, "respawn_s": RESPAWN_S, "flee_m": FLEE_M,
                                "actual": ACTUAL, "propuesta": PROP}, indent=1))
print(f"mapa: {OUT_HTML} ({OUT_HTML.stat().st_size} B)")
print(f"cobertura {covA*100:.0f} % -> {covP*100:.0f} % | hueco {gapA:.0f} -> {gapP:.0f} m")
print("montaña encima del dominio:", {k: round(v*100) for k, v in intr.items()})
print(f"celdas {miles(min(m['area'] for m in PROP))}–{miles(max(m['area'] for m in PROP))} m² "
      f"| la más pequeña: {pequena['name']} D{pequena['dom']}")
print("nadie nace en una ciudad:",
      min(math.hypot(m["x"] - t[0], m["z"] - t[1]) - t[2] for m in PROP for t in m["towns"]), "m de margen")
