"""Terreno, fondali reali, galleria, strada, ponte ad arco ed edifici -> output/scena.npz + output/foto.jpg (metri, origine O, Z = quota sul mare)."""
import heapq, json, pathlib
import numpy as np, tifffile, shapely
from PIL import Image
from pyproj import Transformer
from scipy import ndimage as ndi
from shapely.geometry import LineString, Polygon, box
from shapely.ops import polygonize, unary_union

R = pathlib.Path(__file__).resolve().parent.parent; D, OUT = R / "data", R / "output"; OUT.mkdir(exist_ok=True)
X0, Y0, X1, Y1 = 531700, 4557440, 535700, 4563200
OX, OY = 533700, 4560800
UTM = Transformer.from_crs(4326, 32632, always_xy=True); LL = Transformer.from_crs(32632, 4326, always_xy=True)
rng = np.random.default_rng(7)

# ------------------------------------------------------------ raccoglitore di maglie, una per materiale
M = {}
def add(mat, V, F):
    V, F = np.asarray(V, float).reshape(-1, 3), np.asarray(F, int).reshape(-1, 3)
    m = M.setdefault(mat, [[], [], 0]); m[0].append(V); m[1].append(F + m[2]); m[2] += len(V)
def quads(q): q = np.asarray(q).reshape(-1, 4); return np.vstack([q[:, :3], q[:, [0, 2, 3]]])
def spazzata(mat, S, tappi=True):
    """S: (n sezioni, k punti, 3), sezione chiusa percorsa in senso antiorario vista da chi avanza al contrario."""
    S = np.asarray(S, float); n, k = S.shape[:2]
    i, j = np.meshgrid(np.arange(n - 1), np.arange(k), indexing="ij"); j2 = (j + 1) % k
    F = [quads(np.stack([i * k + j, i * k + j2, (i + 1) * k + j2, (i + 1) * k + j], -1))]
    if tappi:
        t = np.array([(0, a + 1, a) for a in range(1, k - 1)]); F += [t, t[:, ::-1] + (n - 1) * k]
    add(mat, S.reshape(-1, 3), np.vstack(F))
def tubo(mat, p, q, r, k=6, r2=None):
    p, q = np.asarray(p, float), np.asarray(q, float); d = q - p; d /= np.linalg.norm(d)
    a = np.cross(d, (0, 0, 1) if abs(d[2]) < .9 else (1, 0, 0)); a /= np.linalg.norm(a); b = np.cross(d, a)
    t = np.arange(k) * 2 * np.pi / k; c = np.cos(t)[:, None] * a + np.sin(t)[:, None] * b
    spazzata(mat, [p + c * r, q + c * (r if r2 is None else r2)])
def nastro(mat, A, B):
    n = len(A); i = np.arange(n - 1)
    add(mat, np.vstack([A, B]), quads(np.stack([i, i + n, i + n + 1, i + 1], -1)))

# ------------------------------------------------------------ quote e coste
dem = tifffile.imread(D / "cop30_N41_E009.tif").astype(np.float32); NY, NX = dem.shape
def cop(x, y, ordine=1, a=dem):
    lo, la = LL.transform(x, y)
    return ndi.map_coordinates(a, [(42 - la) * NY - .5, (lo - 9) * NX - .5], order=ordine, mode="nearest")
righe = [LineString([UTM.transform(g["lon"], g["lat"]) for g in e["geometry"]])
         for e in json.load(open(D / "coste.json", encoding="utf8"))["elements"]]
bb = box(X0 - 500, Y0 - 500, X1 + 500, Y1 + 500)
facce = polygonize(unary_union([l.intersection(bb) for l in righe] + [bb.exterior]))
terra = []
for p in facce:
    c = p.representative_point(); bx = p.bounds
    gx, gy = np.meshgrid(np.linspace(bx[0], bx[2], 40), np.linspace(bx[1], bx[3], 40))
    ok = shapely.contains_xy(p, gx, gy)
    f = (cop(gx[ok], gy[ok], 0) != 0).mean() if ok.any() else 1
    if f > .4 or p.area < 3000: terra.append(p)
terra = unary_union(terra); shapely.prepare(terra)
C = 5.0
gx = np.arange(X0, X1 + 1, C); gy = np.arange(Y1, Y0 - 1, -C); GX, GY = np.meshgrid(gx, gy)
T = shapely.contains_xy(terra, GX, GY)
dt = ndi.distance_transform_edt(T) * C; dm = ndi.distance_transform_edt(~T) * C
# fondali: celle EMODnet 2024 lontane dalla riva + quota zero sulla linea di costa, interpolate
from scipy.interpolate import LinearNDInterpolator
pg = tifffile.TiffFile(D / "emodnet_2024.tif").pages[0]; bt = pg.asarray().astype(float); mt = pg.tags["ModelTransformationTag"].value
bi, bj = np.mgrid[:bt.shape[0], :bt.shape[1]]
ex, ey = UTM.transform(mt[3] + (bj + .5) * mt[0], mt[7] + (bi + .5) * mt[5])
ok = (ex > X0 - 450) & (ex < X1 + 450) & (ey > Y0 - 450) & (ey < Y1 + 450) & np.isfinite(bt) & (bt < -1)
pe = np.c_[ex[ok], ey[ok], bt[ok]]; dist = shapely.distance(terra, shapely.points(pe[:, :2])); pe = pe[dist > 25]
riva = []
for g in terra.geoms:
    b_ = g.exterior; n = max(int(b_.length / 25), 4); riva += [b_.interpolate(t, normalized=True).coords[0] for t in np.arange(n) / n]
riva = np.array(riva)
FON = LinearNDInterpolator(np.vstack([pe[:, :2], riva]), np.r_[pe[:, 2], np.zeros(len(riva))])(GX, GY)
FON = np.nan_to_num(FON, nan=-1.)
FON = np.minimum(ndi.gaussian_filter(FON, 4), -.04 * np.minimum(dm, 12) - .02 * dm.clip(0, 40)); print("punti di fondale reali usati", len(pe), "massimo nel riquadro", FON.min().round(1))
liscio = ndi.gaussian_filter(ndi.minimum_filter(dem, 3), 1.0) * .6 + ndi.gaussian_filter(dem, .8) * .4
H = cop(GX, GY, 3, liscio)
H = np.where(T, np.minimum(np.maximum(H, .9 + np.minimum(dt, 30) * .02), 1.0 + dt * .45), np.minimum(FON, -.05))

class Ponte:
    def __init__(s, a, b, za, zb, zm):
        s.a, b = np.array(a, float), np.array(b, float); s.L = np.hypot(*(b - s.a)); s.u = (b - s.a) / s.L
        s.n = np.array([s.u[1], -s.u[0]]); s.za, s.zb, s.c = za, zb, zm - (za + zb) / 2
    def z(s, d): t = np.asarray(d) / s.L; return s.za * (1 - t) + s.zb * t + 4 * s.c * t * (1 - t)
    def p(s, d, n=0., dz=0.):
        d, n, dz = np.broadcast_arrays(np.asarray(d, float), n, dz)
        xy = s.a + d[..., None] * s.u + n[..., None] * s.n
        return np.concatenate([xy, (s.z(d) + dz)[..., None]], -1)
    def q(s, d, n, z): xy = s.a + d * s.u + n * s.n; return np.array([xy[0], xy[1], z])
def quota(x, y):
    r = ndi.map_coordinates(H, [np.atleast_1d(Y1 - np.asarray(y)) / C, np.atleast_1d(np.asarray(x) - X0) / C], order=1, mode="nearest")
    return r if np.ndim(x) else float(r[0])

# ------------------------------------------------------------ galleria: asse in pianta e profilo
def raccorda(V, R, passo=1.):
    V = [np.array(v, float) for v in V]; out = [V[0]]
    for a, v, b, r in zip(V, V[1:], V[2:], R):
        d1 = (v - a) / np.hypot(*(v - a)); d2 = (b - v) / np.hypot(*(b - v)); ang = np.arccos(np.clip(d1 @ d2, -1, 1)); t = r * np.tan(ang / 2)
        sg = np.sign(d1[0] * d2[1] - d1[1] * d2[0]); c = v - d1 * t + sg * r * np.array([-d1[1], d1[0]]); p0 = v - d1 * t - c
        for f in np.linspace(0, ang, max(int(ang * r / 5), 4)): cs, sn = np.cos(sg * f), np.sin(sg * f); out.append(c + [p0[0] * cs - p0[1] * sn, p0[0] * sn + p0[1] * cs])
    out.append(V[-1]); l = LineString(out); n = int(l.length / passo); return np.array([l.interpolate(t, normalized=True).coords[0] for t in np.linspace(0, 1, n + 1)])
class Tunnel(Ponte):
    def __init__(s, P): 
        s.P = P; s.S = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]; s.L = s.S[-1]
        t = np.gradient(P, axis=0); t /= np.hypot(*t.T)[:, None]; s.N = np.stack([t[:, 1], -t[:, 0]], 1)
    def z(s, d): return np.interp(d, s.S, s.Z)
    def xy(s, d, n): 
        i = lambda a: np.interp(d, s.S, a)
        return np.stack([i(s.P[:, 0]) + n * i(s.N[:, 0]), i(s.P[:, 1]) + n * i(s.N[:, 1])], -1)
    def p(s, d, n=0., dz=0.):
        d, n, dz = np.broadcast_arrays(np.asarray(d, float), n, dz); return np.concatenate([s.xy(d, n), (s.z(d) + dz)[..., None]], -1)
    def q(s, d, n, z): return np.r_[s.xy(d, n), z]
E_ = (534500, 4561480)
A = Tunnel(raccorda([(533600, 4558262), (532700, 4558060), (533930, 4560520), E_], [300, 600]))
SUOLO = quota(*A.P.T); mare_ = ~shapely.contains_xy(terra, *A.P.T)
VOLTA, FONDO, COP, PEND = 8.4, 3.8, 20., .05          # estradosso sopra/sotto la strada, roccia minima, pendenza massima
serve = np.where(mare_, SUOLO - COP - VOLTA, 1e9)
l1, l2 = SUOLO[0] + .4 - PEND * A.S, SUOLO[-1] + .4 - PEND * (A.L - A.S)
A.Z = ndi.gaussian_filter1d(np.maximum(np.maximum(l1, l2), serve.min() - .8 + .003 * np.abs(A.S - A.S[np.argmin(serve)])), 35, mode="nearest")
cop_ = SUOLO - A.Z - VOLTA; S0 = A.S[np.argmax(cop_ > .8)]; S1 = A.S[len(cop_) - 1 - np.argmax(cop_[::-1] > .8)]
fatti = dict(galleria=S1 - S0, totale=A.L, sottomare=float(mare_.sum() * A.S[1]), fondale=float(SUOLO[mare_].min()), strada_min=float(A.Z.min()),
             copertura=float(cop_[mare_].min()), copertura_s=float(A.S[mare_][np.argmin(cop_[mare_])]), pendenza=float(np.abs(np.gradient(A.Z, A.S)).max() * 100))
print({k: round(v, 1) for k, v in fatti.items()}, "imbocchi", S0.round(), S1.round(), "quote", A.Z[0].round(1), A.Z[-1].round(1))
b0, b1 = np.array([534566, 4561762.]), np.array([534500, 4562655.])
B = Ponte(b0, b1, float(quota(*b0)) + 1.0, 3.2, 18)

# ------------------------------------------------------------ strade nuove
vie = [e for e in json.load(open(D / "strade.json", encoding="utf8"))["elements"] if "geometry" in e]
def curva(pts, passo=8., giri=4):
    P = np.array(pts, float)
    for _ in range(giri):
        P = np.vstack([P[:1], np.stack([P[:-1] * .75 + P[1:] * .25, P[:-1] * .25 + P[1:] * .75], 1).reshape(-1, 2), P[-1:]])
    l = LineString(P); n = max(int(l.length / passo), 2); return np.array([l.interpolate(t, normalized=True).coords[0] for t in np.linspace(0, 1, n + 1)])
dirE = A.P[-1] - A.P[-20]; dirE /= np.hypot(*dirE); dir0 = A.P[0] - A.P[20]; dir0 /= np.hypot(*dir0)
isola = curva([A.P[-1], A.P[-1] + 60 * dirE, b0 - 80 * B.u, b0])
nodi = np.array([UTM.transform(g["lon"], g["lat"]) for e in vie if e["tags"]["highway"] in ("primary", "secondary", "tertiary") for g in e["geometry"]])
vic = lambda p: nodi[np.argmin(np.hypot(*(nodi - p).T))]
palau = curva([vic(A.P[0] + 70 * dir0), A.P[0] + 25 * dir0, A.P[0]], 4); chiara = curva([b1, vic(b1 + 12 * B.u)], 4)
print("strada isola %.0f m, raccordo Palau %.0f m, Punta Chiara %.0f m" % tuple(LineString(p).length for p in (isola, palau, chiara)))
nuove = []
for P, za, zb, w in ((isola, A.Z[-1], B.za, 4.5), (palau, None, A.Z[0], 4.5), (chiara, B.zb, None, 4.0)):
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]; z = quota(*P.T) + .5
    z = ndi.gaussian_filter1d(z, 5, mode="nearest") if len(z) > 8 else z
    for zz, dd in ((za, d), (zb, d[-1] - d)):
        if zz is not None: k = np.clip(1 - dd / max(min(90, d[-1]), 1), 0, 1); k = k * k * (3 - 2 * k); z = z * (1 - k) + zz * k
    nuove.append((P, z, w))
    # spiana il terreno sotto la strada
    fitti = np.array([LineString(P).interpolate(t, normalized=True).coords[0] for t in np.linspace(0, 1, int(d[-1] / 2) + 2)])
    zf = np.interp(np.linspace(0, d[-1], len(fitti)), d, z)
    I = np.full(H.shape, True); ZR = np.zeros(H.shape)
    r, c = ((Y1 - fitti[:, 1]) / C).round().astype(int), ((fitti[:, 0] - X0) / C).round().astype(int)
    ZR[r, c] = zf; I[r, c] = False
    dd, (ri, ci) = ndi.distance_transform_edt(I, return_indices=True); dd = dd * C
    k = np.clip((dd - 9) / 16, 0, 1); k = k * k * (3 - 2 * k)
    H = np.where(T & (dd < 25), (ZR[ri, ci] - .35) * (1 - k) + H * k, H)
def lato(P):
    t = np.gradient(P, axis=0); t /= np.hypot(*t.T)[:, None]; return np.stack([t[:, 1], -t[:, 0]], 1)
def striscia(mat, P, z, n, a, b, dz=0.): nastro(mat, np.c_[P + n * a, z + dz], np.c_[P + n * b, z + dz])
for P, z, w in nuove:
    n = lato(P); striscia("asfalto", P, z, n, -w, w)
    for s in (-1, 1): striscia("righe", P, z, n, s * (w - .55) - .1, s * (w - .55) + .1, .04)
    m = len(P)
    for i in range(0, m - 1, 2): striscia("righe", P[i:i+2], z[i:i+2], n[i:i+2], -.1, .1, .04)
for br, hw in ((B, 7),):
    dx, dy = GX - br.a[0], GY - br.a[1]; s = dx * br.u[0] + dy * br.u[1]; n = np.abs(dx * br.n[0] + dy * br.n[1])
    q = (s > 0) & (s < br.L) & (n < hw + 8); H = np.where(q, np.minimum(H, br.z(np.clip(s, 0, br.L)) - .6), H)

# ------------------------------------------------------------ ponti
def impalcato(br, sez, passo=10.):
    d = np.linspace(0, br.L, int(br.L / passo) + 1); return d, np.stack([br.p(d, n, z) for n, z in sez], 1)
def lungo(mat, br, a, b, dz, passo=10.):
    d = np.linspace(0, br.L, int(br.L / passo) + 1); nastro(mat, br.p(d, a, dz), br.p(d, b, dz))
def barra(mat, br, n0, n1, z0, z1, d0=0, d1=None):
    d = np.linspace(d0, br.L if d1 is None else d1, int(br.L / 10) + 1)
    spazzata(mat, np.stack([br.p(d, n0, z0), br.p(d, n1, z0), br.p(d, n1, z1), br.p(d, n0, z1)], 1))
def arredo(br, strada, bordo):
    lungo("asfalto", br, -strada, strada, .03)
    for s in (-1, 1):
        a, b = sorted((s * (strada + .45), s * (bordo - .25))); lungo("ciclabile", br, a, b, .05)
        lungo("righe", br, s * (strada - .5) - .1, s * (strada - .5) + .1, .06)
        barra("acciaio", br, *sorted((s * (strada + .1), s * (strada + .35))), .02, .8)
        for h in (.55, 1.25): barra("acciaio", br, *sorted((s * (bordo - .12), s * (bordo - .04))), h - .05, h + .05)
        for d in np.arange(2, br.L, 4.): barra2(br, d, s * (bordo - .08), .05, 0, 1.25)
        for d in np.arange(20 + 10 * (s > 0), br.L - 5, 40.):
            n = s * (strada + .22); tubo("lampioni", br.p(d, n), br.p(d, n, 8.5), .11, 6, .07)
            tubo("lampioni", br.p(d, n, 8.5), br.p(d, n - s * 2.2, 8.9), .06, 5); tubo("luci", br.p(d, n - s * 1.4, 8.72), br.p(d, n - s * 2.3, 8.86), .13, 6)
    for d in np.arange(3, br.L - 4, 9.): nastro("righe", br.p([d, d + 3.], -.09, .06), br.p([d, d + 3.], .09, .06))
def barra2(br, d, n, r, z0, z1):
    spazzata("acciaio", [[br.p(d + i, n + j, z) for i, j in ((-r, -r), (r, -r), (r, r), (-r, r))][::-1] for z in (z0, z1)], False)
def blocco(mat, br, d, n, z0, z1, a, b, a2=None, b2=None, k=16):
    """pilastro a pianta arrotondata; a = lungo il ponte, b = trasversale"""
    t = np.arange(k) * 2 * np.pi / k; c, s = np.cos(t), np.sin(t); e = .55
    X, Y = np.sign(c) * np.abs(c) ** e, np.sign(s) * np.abs(s) ** e
    S = [[br.q(d + x * aa / 2, n + y * bb / 2, z) for x, y in zip(X, Y)][::-1] for z, aa, bb in ((z0, a, b), (z1, a2 or a, b2 or b))]
    spazzata(mat, S)
def suolo(br, d): x, y = br.a + d * br.u; return float(quota(x, y))
def pile(br, dove, sotto, larg):
    for d in dove:
        g = suolo(br, d); z = float(br.z(d)) - sotto
        if z - g < 2.5: continue
        if g < 0: blocco("calcestruzzo", br, d, 0, -4, 2.2, 7, larg + 3)
        blocco("calcestruzzo", br, d, 0, max(g - 3, -4), z - 1.6, 2.6, larg * .62); blocco("calcestruzzo", br, d, 0, z - 1.8, z + .1, 2.6, larg * .62, 3.2, larg)
def spalla(br, d0, d1, w):
    P = []
    for d in np.linspace(d0, d1, 6): P.append([br.q(d, n, z) for n, z in ((-w, float(br.z(d)) - .4), (w, float(br.z(d)) - .4), (w, suolo(br, d) - 3), (-w, suolo(br, d) - 3))][::-1])
    spazzata("granito", P)

# A - galleria
def anello(r0, r1, a0, a1, k, zc):      # settore di corona circolare (n, dz), chiuso
    t = np.linspace(a0, a1, k); return [(r1 * np.sin(x), zc + r1 * np.cos(x)) for x in t] + [(r0 * np.sin(x), zc + r0 * np.cos(x)) for x in t[::-1]]
def sweep(mat, br, sez, d0, d1, passo=10.):
    d = np.linspace(d0, d1, max(int((d1 - d0) / passo), 1) + 1); spazzata(mat, np.stack([br.p(d, n, z) for n, z in sez], 1))
ZC = 2.3                                 # asse del cerchio sopra la strada; raggio interno 5,6 m
sweep("rivestimento", A, anello(5.6, 6.1, -np.pi, 0, 13, ZC), S0, S1); sweep("rivestimento__in", A, anello(5.6, 6.1, 0, np.pi, 13, ZC), S0, S1)
sweep("asfalto", A, [(-4, -.4), (4, -.4), (4, 0), (-4, 0)], 0, A.L); sweep("calcestruzzo", A, [(-5.05, -.9), (5.05, -.9), (5.05, -.41), (-5.05, -.41)], 0, A.L)
for s in (-1, 1):
    a, b = sorted((s * 4., s * 5.1)); sweep("marciapiede", A, [(a, -.4), (b, -.4), (b, .18), (a, .18)], 0, A.L)
    a, b = sorted((s * 3.62, s * 3.8)); sweep("righe", A, [(a, .01), (b, .01), (b, .035), (a, .035)], 0, A.L)
    sweep("fascia" if s < 0 else "fascia__in", A, [(s * 5.52, 1.2), (s * 5.56, 1.2), (s * 5.45, 3.4), (s * 5.41, 3.4)], S0, S1)
for d in np.arange(3, A.L - 4, 9.): nastro("righe", A.p([d, d + 3.], -.09, .035), A.p([d, d + 3.], .09, .035))
for d in np.arange(S0 + 4, S1 - 5, 9.):
    for s in (-1, 1): sweep("luci_galleria" if s < 0 else "luci_galleria__in", A, [(s * 2.9 - .22, 6.72), (s * 2.9 + .22, 6.72), (s * 2.9 + .22, 6.86), (s * 2.9 - .22, 6.86)], d, d + 5, 5)
for d in np.arange(S0 + 100, S1 - 60, 200.):
    for s in (-.85, .85): tubo("acciaio", A.p(d, s, 7.05), A.p(d + 4, s, 7.05), .55, 12)
sweep("rivestimento_servizio", A, [(-25 + 2.4 * np.sin(t), 1.2 + 2.4 * np.cos(t)) for t in np.arange(12) * np.pi / 6], S0, S1)
for i, d in enumerate(np.arange(S0 + 150, S1 - 100, 250.)):
    tubo("rivestimento_servizio", A.p(d, -6, 1.3), A.p(d, -22.7, 1.3), 1.7, 10)
    sweep("verde", A, [(-5.3, .18), (-4.98, .18), (-4.98, 2.5), (-5.2, 2.5)], d - .8, d + .8, 2); sweep("verde", A, [(-5.2, 3.3), (-4.4, 3.3), (-4.4, 3.9), (-5.2, 3.9)], d - .06, d + .06, 1)
def frontone(d, verso):
    alto = max(quota(*A.xy(d, 0)) - A.z(d) + 1.2, 10.4)
    pol = Polygon([(-13, -1), (13, -1), (13, alto - 1), (9, alto), (-9, alto), (-13, alto - 1)]).difference(Polygon(anello(0, 5.62, -np.pi, np.pi, 40, ZC)[:40]).union(box(-5.05, -1, 5.05, 1)))
    for dd in (0, -1.2 * verso):
        for t in shapely.constrained_delaunay_triangles(pol).geoms:
            v = np.array(t.exterior.coords)[:3]; add("granito", [A.p(d + dd, n, z) for n, z in v], [(0, 1, 2)])
    sweep("calcestruzzo", A, [(-9.3, alto), (9.3, alto), (9.3, alto + .5), (-9.3, alto + .5)], *sorted((d + .4 * verso, d - 1.8 * verso)))
frontone(S0, 1); frontone(S1, -1)
for a, b in ((0, S0), (S1, A.L)):        # trincee: muri e cordoli a livello del terreno
    d = np.linspace(a, b, max(int((b - a) / 6), 2) + 1)
    for s in (-1, 1):
        g = np.array([max(quota(*A.xy(x, s * 11)), A.z(x) + .25) for x in d]); q = lambda n, z: np.c_[A.xy(d, n * s), z]
        spazzata("granito", np.stack([q(5.1, A.z(d) - 1), q(5.7, A.z(d) - 1), q(5.7, g + 1.0), q(5.1, g + 1.0)], 1)); [nastro(m_, q(5.65, g + .1), q(13.5, g + .05)) for m_ in ("terreno__out", "terreno_web__out")]

# B - arco
d, S = impalcato(B, [(-7, 0), (-7, -.6), (-4, -2.2), (4, -2.2), (7, -.6), (7, 0)]); spazzata("impalcato", S); arredo(B, 3.9, 7)
c0, LU, FR = 392., 240., 44.
s0, s1 = c0 - LU / 2, c0 + LU / 2
t = np.linspace(0, 1, 41); fz = 4 * FR * t * (1 - t); dd = s0 + LU * t
costa = {}
for s in (-1, 1):
    n = s * (7.9 - 4.2 * fz / FR); base = np.linspace(float(B.z(s0)), float(B.z(s1)), 41) - 1.
    asse = np.array([B.q(a, b, z) for a, b, z in zip(dd, n, base + fz)]); costa[s] = asse
    h = 1.9 - .5 * fz / FR; S = []
    tg = np.gradient(asse, axis=0); tg /= np.linalg.norm(tg, axis=1)[:, None]; nn = np.array([*B.n, 0]); up = np.cross(nn, tg)
    for i in range(41): S.append([asse[i] + nn * x * .75 + up[i] * y * h[i] / 1.5 for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    spazzata("arco", S)
    for i in range(3, 38):
        for v in (-9, 9):
            q = dd[i] + v
            if s0 + 6 < q < s1 - 6: tubo("stralli", asse[i], B.p(q, s * 6.8, .1), .07, 5)
for i in range(8, 33, 4): tubo("arco", costa[-1][i], costa[1][i], .55, 8)
for q in (s0, s1):
    blocco("calcestruzzo", B, q, 0, -5, 3, 12, 24)
    for s in (-1, 1): blocco("calcestruzzo", B, q, s * 6.6, 0, float(B.z(q)) - 1.4, 4, 3.6, 3.4, 3.)
    blocco("calcestruzzo", B, q, 0, float(B.z(q)) - 4.2, float(B.z(q)) - 2.1, 3, 15)
pile(B, np.r_[s0 - np.arange(1, 6) * 42, s1 + np.arange(1, 9) * 42].clip(8, B.L - 8), 2.2, 9)
spalla(B, 0, 22, 6.6); spalla(B, B.L - 45, B.L, 6.6)

# ------------------------------------------------------------ spaccato: tutto cio' che sta a est dell'asse si puo' togliere
sp = (A.S >= S0) & (A.S <= S1); asse = LineString(A.P[sp][::4].tolist() + [A.P[sp][-1].tolist()])
REG = Polygon(list(asse.coords) + [(X1 + 50, 4561390), (X1 + 50, 4558340), (533620, 4558340)]).buffer(0)
if REG.geom_type != "Polygon": REG = max(REG.geoms, key=lambda g: g.area)
shapely.prepare(REG)
def lato_(x, y): return "__in" if shapely.contains_xy(REG, x, y) else "__out"

# traffico, per dare la scala
def auto(br, d, corsia, col, lung=4.4, alt=1.5, larg=1.8):
    def scatola(mat, d0, d1, z0, z1, w0, w1, r=0):
        spazzata(mat, [[br.p(a, corsia + n, z) for a, n in ((d0+q, -w), (d1-q, -w), (d1-q, w), (d0+q, w))][::-1] for z, w, q in ((z0, w0, 0), (z1, w1, r))])
    if alt > 2.5: scatola(col, d, d + lung * .8, .6, alt, larg/2, larg/2); scatola("auto_bianca", d + lung * .82, d + lung, .5, alt * .8, larg/2, larg/2); return
    scatola(col, d, d + lung, .3, .85, larg/2, larg/2); scatola("vetri", d + .7, d + lung - 1.0, .85, alt, larg/2 - .05, larg/2 - .3, .5)
for br, c in ((A, 1.9), (B, 1.9)):
    for v in (-1, 1):
        d = 30.
        while d < br.L - 25:
            q = rng.random(); auto(br, d, v * c, *(("auto_bianca", 11, 3.4, 2.4) if q < .1 else (rng.choice(["auto_rossa", "auto_bianca", "auto_blu", "auto_grigia"]),)))
            d += rng.uniform(35, 120)
def scafo(x, y, ang, L, W, z, mat, livelli=()):
    c, s = np.cos(ang), np.sin(ang); f = np.array([(-.5, -.42), (.2, -.5), (.38, -.33), (.5, 0), (.38, .33), (.2, .5), (-.5, .42)])
    def anello(sc, zz, sp=0): P = f * [L, W] * sc + [sp, 0]; return np.c_[x + P[:, 0]*c - P[:, 1]*s, y + P[:, 0]*s + P[:, 1]*c, np.full(7, zz)][::-1]
    spazzata(mat, [anello(np.array([.95, .85]), -1), anello(np.array([1, 1]), z)])
    for (z0, z1, sl, sw, sp, m) in livelli: spazzata(m, [anello(np.array([sl, sw]), z0, sp), anello(np.array([sl * .97, sw]), z1, sp)])
scafo(532760, 4560350, 1.12, 88, 16, 6, "nave_blu__out", [(6, 9.5, .9, .95, -2, "auto_bianca__out"), (9.5, 12.5, .6, .85, -4, "auto_bianca__out"), (12.5, 15, .16, .7, 14, "vetri__out"), (12.5, 17, .08, .25, -16, "auto_rossa__out")])
for x, y, a in ((533500, 4559250, .4), (533100, 4559600, 2.2), (534100, 4559350, 1.1), (534250, 4562250, .2), (534850, 4562080, 2.8), (533000, 4561300, 1.), (532400, 4560300, 2.), (534900, 4559150, .7)):
    j_ = lato_(x, y); scafo(x, y, a, 13, 4, 1.4, "auto_bianca" + j_); tubo("lampioni" + j_, (x, y, 1), (x, y, 14), .09)
    q = np.array([np.cos(a), np.sin(a)]); add("vele" + j_, [(x+q[0]*.3, y+q[1]*.3, 13.5), (x+q[0]*.3, y+q[1]*.3, 2), (x+q[0]*6, y+q[1]*6, 1.8), (x-q[0]*.3, y-q[1]*.3, 13), (x-q[0]*.3, y-q[1]*.3, 2.6), (x-q[0]*5, y-q[1]*5, 2.6)], [(0, 1, 2), (3, 4, 5)])

# ------------------------------------------------------------ edifici
def alt_ed(t, a):
    if "building:levels" in t:
        try: return float(t["building:levels"]) * 3.1 + .6
        except ValueError: pass
    f = dict(church=13, chapel=7, ruins=2.5, roof=3, garage=3, garages=3, shed=2.5, hut=2.5, kiosk=3, industrial=7, warehouse=7, school=9, hospital=12, public=10, bunker=2)
    return f.get(t.get("building"), 3.3 if a < 40 else 6.2 if a < 110 else 8.5 if a < 300 else 10.5)
via = unary_union([LineString(A.P[A.S <= S0 + 10]).buffer(16), LineString(A.P[A.S >= S1 - 10]).buffer(16), LineString([B.a, b1]).buffer(9)] + [LineString(p).buffer(7) for p, _, _ in nuove])
nb = tolti = 0; riq = box(X0 + 5, Y0 + 5, X1 - 5, Y1 - 5)
for e in json.load(open(D / "buildings.json", encoding="utf8"))["elements"]:
    an = [e["geometry"]] if "geometry" in e else [m["geometry"] for m in e.get("members", []) if m.get("role") == "outer" and "geometry" in m]
    for g in an:
        if len(g) < 4: continue
        p = Polygon([UTM.transform(q["lon"], q["lat"]) for q in g])
        if not p.is_valid: p = p.buffer(0)
        if p.geom_type != "Polygon" or p.area < 12 or not riq.contains(p): continue
        if p.intersects(via): tolti += 1; continue
        p = shapely.geometry.polygon.orient(Polygon(p.exterior).simplify(.3)); c = np.array(p.exterior.coords)[:-1]; n = len(c)
        q = quota(*c.T); z0, z1 = q.min() - 1, max(q.mean(), .8) + alt_ed(e.get("tags", {}), p.area) * rng.uniform(.9, 1.12)
        i = np.arange(n); j = (i + 1) % n; j_ = lato_(*c.mean(0))
        add(f"muro_{rng.choice(5, p=[.34, .24, .18, .14, .10])}" + j_, np.vstack([np.c_[c, np.full(n, z0)], np.c_[c, np.full(n, z1)]]), quads(np.stack([i, j, j + n, i + n], -1)))
        tr = [t for t in shapely.constrained_delaunay_triangles(p).geoms]
        v = np.array([np.array(shapely.geometry.polygon.orient(t).exterior.coords)[:3] for t in tr])
        add("tetti" + j_, np.c_[v.reshape(-1, 2), np.full(len(v) * 3, z1)], np.arange(len(v) * 3)); nb += 1
print("edifici", nb, "tolti per i lavori", tolti)

# ------------------------------------------------------------ terreno e fondale, divisi lungo l'asse della galleria
BASE = -115.
bordo_reg = REG.boundary
trinc = unary_union([LineString(A.P[A.S <= S0 + 4]).buffer(26), LineString(A.P[A.S >= S1 - 4]).buffer(26)])
def quota_fine(x, y):
    z = quota(x.ravel(), y.ravel()).reshape(x.shape)
    for a, b in ((0, S0), (S1, A.L)):
        m = (A.S >= a) & (A.S <= b); l = A.P[m][::2]; d2 = np.hypot(x[..., None] - l[:, 0], y[..., None] - l[:, 1]); i = d2.argmin(-1)
        z = np.where((d2.min(-1) < 9.3), np.minimum(z, A.Z[m][::2][i] - .55), z)
    return z
def facce_griglia(ny, nx, cel):
    idx = np.arange(ny * nx).reshape(ny, nx); return quads(np.stack([idx[:-1, :-1][cel], idx[1:, :-1][cel], idx[1:, 1:][cel], idx[:-1, 1:][cel]], -1))
def emetti(nome, V, F):
    if len(F): us, inv = np.unique(F, return_inverse=True); add(nome, V[us], inv.reshape(-1, 3))
def griglia_divisa(passo, suff):
    X, Y, Z = GX[::passo, ::passo].copy(), GY[::passo, ::passo].copy(), H[::passo, ::passo].copy(); ny, nx = Z.shape; c = C * passo
    cx, cy = X[:-1, :-1] + c / 2, Y[:-1, :-1] - c / 2; dentro = shapely.contains_xy(REG, cx, cy)
    pad = np.pad(dentro.astype(int), 1, mode="edge"); viz = pad[:-1, :-1] + pad[1:, :-1] + pad[:-1, 1:] + pad[1:, 1:]; mix = (viz > 0) & (viz < 4)
    pt = shapely.points(X[mix], Y[mix]); su = shapely.line_interpolate_point(bordo_reg, shapely.line_locate_point(bordo_reg, pt))
    nx_, ny_ = shapely.get_x(su), shapely.get_y(su); bx = (X[mix] <= X0) | (X[mix] >= X1); X[mix] = np.where(bx, X[mix], nx_); Y[mix] = ny_; Z[mix] = quota(X[mix], Y[mix])
    V = np.stack([X, Y, Z], -1).reshape(-1, 3); terr = (Z[:-1, :-1] > 0) | (Z[1:, :-1] > 0) | (Z[:-1, 1:] > 0) | (Z[1:, 1:] > 0)
    fuori = ~shapely.intersects(trinc, shapely.box(cx - c / 2, cy - c / 2, cx + c / 2, cy + c / 2))
    for nome, sel in (("terreno", terr), ("fondale", ~terr)):
        for lat, q in (("__in", dentro), ("__out", ~dentro)): emetti(nome + suff + lat, V, facce_griglia(ny, nx, sel & q & fuori))
    # trincee: stesse celle, ma a 2,5 m
    f = int(c / 2.5); i, j = np.where(~fuori); fi, fj = np.meshgrid(np.arange(f + 1), np.arange(f + 1), indexing="ij")
    px, py = X0 + (j[:, None, None] * c + fj * 2.5), Y1 - (i[:, None, None] * c + fi * 2.5); pz = quota_fine(px, py)
    FF = facce_griglia(f + 1, f + 1, np.ones((f, f), bool))
    add("terreno" + suff + "__out", np.stack([px, py, pz], -1).reshape(-1, 3), (FF[None] + np.arange(len(i))[:, None, None] * (f + 1) ** 2).reshape(-1, 3))
    # pareti dello spaccato: roccia con il vano della galleria, acqua sopra il fondale
    idx = np.arange(ny * nx).reshape(ny, nx); e1 = dentro[:, 1:] != dentro[:, :-1]; e2 = dentro[1:] != dentro[:-1]
    a, b = np.r_[idx[:-1, 1:-1][e1], idx[1:-1, :-1][e2]], np.r_[idx[1:, 1:-1][e1], idx[1:-1, 1:][e2]]
    P_, Q_ = V[a], V[b]; asp = LineString(A.P[sp])
    def quote_(W): 
        pp = shapely.points(W[:, :2]); d = shapely.line_locate_point(asp, pp) + S0; su = shapely.distance(asp, pp) < 1; return su, A.z(d)
    sa, za = quote_(P_); sb, zb = quote_(Q_); g = sa & sb
    def parete(nome, U, W, u0, u1, w0, w1):
        n = len(U); v = np.vstack([np.c_[U[:, :2], u0], np.c_[W[:, :2], w0], np.c_[W[:, :2], w1], np.c_[U[:, :2], u1]]); k = np.arange(n); add(nome, v, quads(np.stack([k, k + n, k + 2 * n, k + 3 * n], -1)))
    sotto = lambda W: np.full(len(W), BASE)
    parete("roccia" + suff, P_[~g], Q_[~g], sotto(P_[~g]), P_[~g][:, 2], sotto(Q_[~g]), Q_[~g][:, 2])
    parete("roccia" + suff, P_[g], Q_[g], sotto(P_[g]), za[g] + ZC - 5.85, sotto(Q_[g]), zb[g] + ZC - 5.85)
    parete("roccia" + suff, P_[g], Q_[g], za[g] + ZC + 5.85, np.maximum(P_[g][:, 2], za[g] + ZC + 5.85), zb[g] + ZC + 5.85, np.maximum(Q_[g][:, 2], zb[g] + ZC + 5.85))
    w = (P_[:, 2] < 0) | (Q_[:, 2] < 0); parete("acqua_taglio" + suff, P_[w], Q_[w], np.minimum(P_[w][:, 2], 0), np.zeros(w.sum()), np.minimum(Q_[w][:, 2], 0), np.zeros(w.sum()))
    # fianchi del blocco
    for r, dn in ((idx[0], dentro[0]), (idx[-1], dentro[-1]), (idx[:, 0], dentro[:, 0]), (idx[:, -1], dentro[:, -1])):
        U, W = V[r[:-1]], V[r[1:]]
        for lat, q in (("__in", dn), ("__out", ~dn)):
            if q.any(): 
                parete("blocco" + suff + lat, U[q], W[q], sotto(U[q]), U[q][:, 2], sotto(W[q]), W[q][:, 2])
                w = q & ((U[:, 2] < 0) | (W[:, 2] < 0))
                if w.any(): parete("acqua_bordo" + suff + lat, U[w], W[w], np.minimum(U[w][:, 2], 0), np.zeros(w.sum()), np.minimum(W[w][:, 2], 0), np.zeros(w.sum()))
griglia_divisa(1, ""); griglia_divisa(2, "_web")
acqua = box(X0, Y0, X1, Y1).difference(terra.buffer(-9).simplify(1.5))
for lat, g in (("__in", acqua.intersection(REG)), ("__out", acqua.difference(REG))):
    for pz in getattr(g, "geoms", [g]):
        if pz.geom_type == "Polygon" and pz.area > 1:
            v = np.array([np.array(t.exterior.coords)[:3] for t in shapely.constrained_delaunay_triangles(pz).geoms]).reshape(-1, 2); add("mare" + lat, np.c_[v, np.zeros(len(v))], np.arange(len(v)))
for lat, g in (("__in", box(X0, Y0, X1, Y1).intersection(REG)), ("__out", box(X0, Y0, X1, Y1).difference(REG))):
    v = np.array([np.array(t.exterior.coords)[:3] for t in shapely.constrained_delaunay_triangles(g).geoms]).reshape(-1, 2); add("base" + lat, np.c_[v, np.full(len(v), BASE)], np.arange(len(v)))
def griglia(nome, X, Y, Z, tieni):
    ny, nx = Z.shape; q = tieni[:-1, :-1] | tieni[1:, :-1] | tieni[:-1, 1:] | tieni[1:, 1:]; emetti(nome, np.stack([X, Y, Z], -1).reshape(-1, 3), facce_griglia(ny, nx, q))
lx = np.arange(X0 - 12000, X1 + 12001, 50.); ly = np.arange(Y1 + 12000, Y0 - 12001, -50.); FX, FY = np.meshgrid(lx, ly)
FZ = cop(FX, FY); dentro = (FX > X0) & (FX < X1) & (FY > Y0) & (FY < Y1)
FZ = np.where(FZ < .3, -6, FZ); FZ[(FX > X0 - 1) & (FX < X1 + 1) & (FY > Y0 - 1) & (FY < Y1 + 1) & dentro] = -30
griglia("lontano", FX, FY, FZ, (FZ > .3) & ~dentro)
griglia("lontano_web", FX[::2, ::2], FY[::2, ::2], FZ[::2, ::2], ((FZ > .3) & ~dentro)[::2, ::2])

# ------------------------------------------------------------ foto: mare al largo uniforme (via le macchie di sole)
W = Image.new("RGB", (6400, 9216))
for i in range(4):
    for j in range(6): W.paste(Image.open(D / "tasselli" / f"foto_{i}_{j}.jpg"), (i * 1600, j * 1536))
FOTO = np.array(W)
vuoto = ndi.binary_opening(FOTO[::8, ::8].min(2) > 247, iterations=6); vuoto = ndi.binary_dilation(vuoto, iterations=8)   # senza foto: si ricopia il terreno accanto
if vuoto.any():
    r_, c_ = np.where(vuoto); r0, r1, c0_, c1_ = r_.min() * 8, min((r_.max() + 1) * 8, 9216), c_.min() * 8, (c_.max() + 1) * 8; w_ = c1_ - c0_
    print("foto mancante, riquadro", (r0, r1, c0_, c1_)); m_ = np.kron(vuoto[r0 // 8:r1 // 8, c0_ // 8:c1_ // 8], np.ones((8, 8), bool)); FOTO[r0:r1, c0_:c1_][m_] = FOTO[r0:r1, c1_:c1_ + w_][:, ::-1][m_]
fondo = np.array([14, 44, 66.])
sm = lambda x, a, b: (lambda k: k * k * (3 - 2 * k))(np.clip((x - a) / (b - a), 0, 1))
grandi = unary_union([p for p in terra.geoms if p.area > 4000]); dg = ndi.distance_transform_edt(~shapely.contains_xy(grandi, GX, GY)) * C
pic = np.asarray(Image.fromarray(FOTO).resize((801, 1153), Image.BOX)).astype(float)
sat = ndi.gaussian_filter(1 - pic.min(2) / np.maximum(pic.max(2), 1), 3)
blu = ndi.gaussian_filter(pic[..., 2] - pic[..., 1], 3)
riflesso = np.clip((.66 - sat) / .2, 0, 1) * np.clip((blu - 1) / 6, 0, 1) * sm(dm, 6, 40)          # chiazze di sole: grigie, lontane dalla riva
K = np.maximum(np.minimum(sm(dg, 50, 200), sm(dm, 4, 22)), riflesso)
K = Image.fromarray(ndi.gaussian_filter(K, 1.5).astype(np.float32)).resize((6400, 9216), Image.BILINEAR)
for r in range(0, 9216, 256):
    k = np.asarray(K.crop((0, r, 6400, r + 256)))[..., None]
    FOTO[r:r+256] = (FOTO[r:r+256] * (1 - k) + fondo * k).astype(np.uint8)
im = Image.fromarray(FOTO); im.save(OUT / "foto.jpg", quality=88); im.resize((3200, 4608), Image.LANCZOS).save(OUT / "foto_web.jpg", quality=80)
# colore del fondale: foto vera vicino a riva, poi tinta per profondita' con isobate ogni 5 m
zf = np.asarray(Image.fromarray(H.astype(np.float32)).resize((1600, 2304), Image.BICUBIC)); prof = np.clip(-zf, 0, 60)
tin = np.stack([np.interp(prof, [0, 5, 10, 20, 30, 38, 45], c) for c in ([222, 190, 140, 84, 48, 28, 18], [208, 206, 188, 150, 112, 78, 52], [168, 182, 182, 168, 146, 118, 92])], -1)
gz = np.hypot(*np.gradient(prof)) + 1e-6
for passo, sp_, f in ((5, .55, .82), (10, 1.0, .62)):
    r = np.abs((prof + passo / 2) % passo - passo / 2) / gz; l = np.clip(sp_ + .5 - r, 0, 1) * (prof > 2.5); tin *= (1 - l * (1 - f))[..., None]
dmp = np.asarray(Image.fromarray(dm.astype(np.float32)).resize((1600, 2304), Image.BILINEAR)); k = sm(dmp, 4, 28)[..., None]
Image.fromarray((np.asarray(im.resize((1600, 2304), Image.BOX)) * (1 - k) + tin * k).clip(0, 255).astype(np.uint8)).save(OUT / "fondale.jpg", quality=88)
# contorno: 28,8 km a 8 m per pixel; dove l'ortofoto manca ripete un tratto di macchia della terraferma
L = np.array(Image.open(D / "tasselli" / "largo.png").convert("RGB")); pezza = L[1420:1620, 920:1110]
pezza = np.concatenate([pezza, pezza[::-1]]); pezza = np.concatenate([pezza, pezza[:, ::-1]], 1)
F_ = np.tile(pezza, (10, 10, 1))[:3600, :3600].copy(); buco = ndi.binary_dilation(L.min(2) > 235, iterations=1) & (ndi.uniform_filter((L.min(2) > 235).astype(np.float32), 9) > .5)
F_[800:2800, 800:2800][~buco] = L[~buco]
Image.fromarray(F_).save(OUT / "largo.jpg", quality=85); Image.fromarray(F_).resize((1800, 1800), Image.LANCZOS).save(OUT / "largo_web.jpg", quality=75)

ris = {}
for k, (v, f, _) in M.items():
    v = np.vstack(v); ris["V_" + k] = (v - [OX, OY, 0]).astype(np.float32); ris["F_" + k] = np.vstack(f).astype(np.int32)
np.savez_compressed(OUT / "scena.npz", **ris)
print({k[2:]: len(v) for k, v in ris.items() if k[0] == "F"})
giro = [np.c_[palau, nuove[1][1]][:-1], A.p(np.linspace(0, A.L, 300), 1.9), np.c_[isola + lato(isola) * 1.9, nuove[0][1]][1:-1], B.p(np.linspace(0, B.L, 50), 1.9)]
giro = np.round(np.vstack(giro) - [OX, OY, 0], 1).tolist(); q = np.linspace(0, A.L, 221)
prof = [[round(float(v), 1) for v in r] for r in zip(q, np.interp(q, A.S, SUOLO), A.z(q), np.interp(q, A.S, mare_.astype(float)) > .5)]
asse_ = np.round(np.c_[A.p(q), np.interp(q, A.S, A.N[:, 0]), np.interp(q, A.S, A.N[:, 1])] - [OX, OY, 0, 0, 0], 3).tolist()
json.dump(dict(giro=giro, profilo=prof, asse=asse_, fatti=fatti, S0=S0, S1=S1, LA=A.L, B=[*(B.a - [OX, OY]), *B.u, B.L, B.za, B.zb, B.c]), open(OUT / "ponti.json", "w"))
