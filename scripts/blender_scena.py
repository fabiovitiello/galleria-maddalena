"""blender -b -P scripts/blender_scena.py -- scena            -> output/galleria_maddalena.blend
   blender -b -P scripts/blender_scena.py -- glb              -> output/galleria_maddalena.glb (per la pagina HTML)
   blender -b -P scripts/blender_scena.py -- vista NOME [perc] [campioni]  -> docs/NOME.png"""
import bpy, json, math, pathlib, sys
import numpy as np
from mathutils import Vector
R = pathlib.Path(__file__).resolve().parent.parent; OUT = R / "output"
arg = sys.argv[sys.argv.index("--") + 1:]; modo = arg[0]; WEB = modo == "glb"
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
X0, Y0, X1, Y1 = -2000, -3360, 2000, 2400

COL = {"asfalto": (.055, .057, .06, .9), "righe": (.8, .8, .78, .6), "ciclabile": (.36, .10, .06, .85), "impalcato": (.72, .73, .72, .5),
       "calcestruzzo": (.46, .44, .41, .85), "torri": (.78, .77, .74, .55), "stralli": (.85, .86, .88, .35), "arco": (.86, .87, .88, .35),
       "acciaio": (.50, .53, .56, .4), "lampioni": (.30, .33, .36, .4), "luci": (1, .85, .6, .3), "luci_rosse": (.9, .05, .03, .3), "granito": (.42, .33, .27, .9),
       "auto_rossa": (.5, .02, .02, .3), "auto_bianca": (.8, .8, .8, .3), "auto_blu": (.02, .08, .3, .3), "auto_grigia": (.2, .21, .22, .3),
       "vetri": (.02, .03, .04, .1), "rivestimento": (.62, .62, .60, .8), "rivestimento_servizio": (.55, .50, .42, .8), "marciapiede": (.34, .34, .34, .9), "fascia": (.10, .30, .42, .4), "luci_galleria": (1, .93, .8, .4),
       "verde": (.02, .55, .22, .4), "macchia": (.10, .105, .055, 1), "roccia": (.33, .25, .20, .95), "blocco": (.33, .25, .20, .95), "base": (.2, .16, .13, .95),
       "acqua_taglio": (.05, .25, .38, .15), "acqua_bordo": (.05, .25, .38, .15), "nave_blu": (.02, .07, .22, .4), "vele": (.9, .9, .86, .8),
       "muro_0": (.72, .68, .60, .9), "muro_1": (.70, .52, .32, .9), "muro_2": (.68, .40, .28, .9), "muro_3": (.76, .62, .42, .9), "muro_4": (.62, .54, .46, .9)}
foto = bpy.data.images.load(str(OUT / ("foto_web.jpg" if WEB else "foto.jpg")))
def nuovo(nome):
    m = bpy.data.materials.new(nome); m.use_nodes = True; return m, m.node_tree, m.node_tree.nodes["Principled BSDF"]
def mat_foto(nome, rough):
    m, t, b = nuovo(nome); i = t.nodes.new("ShaderNodeTexImage"); i.image = foto; i.extension = "EXTEND"
    t.links.new(i.outputs[0], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = rough; b.inputs["Specular IOR Level"].default_value = .2
    return m, t, b, i
def rumore(t, scala, det=6):
    c = t.nodes.new("ShaderNodeTexCoord"); n = t.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scala; n.inputs["Detail"].default_value = det
    t.links.new(c.outputs["Object"], n.inputs["Vector"]); return n
def rilievo(t, b, uscita, forza, dist):
    u = t.nodes.new("ShaderNodeBump"); u.inputs["Strength"].default_value = forza; u.inputs["Distance"].default_value = dist
    t.links.new(uscita, u.inputs["Height"]); t.links.new(u.outputs[0], b.inputs["Normal"])
MAT = {}
for k, (r, g, b_, ro) in COL.items():
    if k[:4] == 'muro': r, g, b_ = r * .75, g * .72, b_ * .68
    m, t, b = nuovo(k); b.inputs["Base Color"].default_value = (r, g, b_, 1); b.inputs["Roughness"].default_value = ro; m.diffuse_color = (r, g, b_, 1)
    if k in ("luci_galleria", "verde"): b.inputs["Emission Color"].default_value = (r, g, b_, 1); b.inputs["Emission Strength"].default_value = 14 if k == "luci_galleria" else 2
    if k[:5] == "acqua": b.inputs["Alpha"].default_value = .45
    if k in ("luci", "luci_rosse"): b.inputs["Emission Color"].default_value = (r, g, b_, 1); b.inputs["Emission Strength"].default_value = 1.5
    MAT[k] = m
m, t, b, i = mat_foto("terreno", .95); MAT["terreno"] = MAT["terreno_web"] = m
if not WEB: rilievo(t, b, i.outputs[0], .7, 2.0)
m, t, b, i = mat_foto("fondale", .95); i.image = fondo = bpy.data.images.load(str(OUT / "fondale.jpg")); MAT["fondale"] = m
MAT["tetti"] = mat_foto("tetti", .9)[0]
m, t, b, i = mat_foto("mare", .12); MAT["mare"] = m; b.inputs["Specular IOR Level"].default_value = .5
def acqua(t, b):
    if WEB: return
    n = rumore(t, .09, 9); rilievo(t, b, n.outputs[0], .55, 1.1)
acqua(t, b)
LARGO = tuple(((v / 255 + .055) / 1.055) ** 2.4 for v in (14, 44, 66))
m, t, b = nuovo("mare_largo"); b.inputs["Base Color"].default_value = (*LARGO, 1); b.inputs["Roughness"].default_value = .12; acqua(t, b); MAT["mare_largo"] = m
m, t, b, i = mat_foto("lontano", 1.0); i.image = bpy.data.images.load(str(OUT / ("largo_web.jpg" if WEB else "largo.jpg"))); largo = i.image; MAT["lontano"] = m

def oggetto(intero, V, F, uv=False, liscio=False):
    nome = intero.split("__")[0].replace("_web", "")
    me = bpy.data.meshes.new(intero); me.vertices.add(len(V)); me.vertices.foreach_set("co", V.astype(np.float32).ravel())
    me.loops.add(F.size); me.loops.foreach_set("vertex_index", F.astype(np.int32).ravel())
    me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(0, F.size, 3, dtype=np.int32))
    if uv:
        l = me.uv_layers.new(name="UV"); p = V[F.ravel()]; a, b, c, d = (-14400, -14400, 14400, 14400) if nome == "lontano" else (X0, Y0, X1, Y1)
        l.data.foreach_set("uv", np.c_[(p[:, 0] - a) / (c - a), (p[:, 1] - b) / (d - b)].astype(np.float32).ravel())
    me.polygons.foreach_set("use_smooth", np.full(len(F), liscio)); me.update(calc_edges=True)
    me.materials.append(MAT[nome]); o = bpy.data.objects.new(intero, me); sc.collection.objects.link(o); return o
Z = np.load(OUT / "scena.npz"); ogg = {}
DIV = ("terreno", "fondale", "roccia", "blocco", "acqua_taglio", "acqua_bordo", "lontano")
nomi = [k[2:] for k in Z.files if k[0] == "V"]
for k in nomi:
    b_ = k.split("__")[0]
    if b_.replace("_web", "") in DIV and b_.endswith("_web") != WEB: continue
    n = b_.replace("_web", ""); ogg[k] = oggetto(k.replace("_web", ""), Z["V_" + k], Z["F_" + k], uv=n in ("terreno", "tetti", "lontano", "fondale", "mare"), liscio=n in ("terreno", "lontano", "fondale"))
def rett(a, b, c, d, z): return [(a, b, z), (c, b, z), (c, d, z), (a, d, z)]
def piano(nome, rr, z, uv=False):
    V = np.array([p for r in rr for p in rett(*r, z)], float); F = np.array([f for i in range(len(rr)) for f in ((4*i, 4*i+1, 4*i+2), (4*i, 4*i+2, 4*i+3))])
    return oggetto(nome, V, F, uv=uv)
g = 200000 if not WEB else 14000
piano("mare_largo", [(-g, -g, X0, g), (X1, -g, g, g), (X0, -g, X1, Y0), (X0, Y1, X1, g)], 0)

if WEB:
    bpy.ops.export_scene.gltf(filepath=str(OUT / "galleria_maddalena.glb"), export_format="GLB", export_image_format="AUTO", export_yup=True, export_animations=False, export_cameras=False, export_lights=False)
    print("GLB", (OUT / "galleria_maddalena.glb").stat().st_size // 1024, "KB"); sys.exit()

# ---------------- luce, cielo, foschia
w = bpy.data.worlds.new("cielo"); sc.world = w; w.use_nodes = True; nt = w.node_tree; bg = nt.nodes["Background"]
cielo = nt.nodes.new("ShaderNodeTexSky"); tipi = [i.identifier for i in cielo.bl_rna.properties["sky_type"].enum_items]
cielo.sky_type = "MULTIPLE_SCATTERING" if "MULTIPLE_SCATTERING" in tipi else "NISHITA"
cielo.sun_disc = False; cielo.sun_elevation = math.radians(38); cielo.sun_rotation = math.radians(125)
nt.links.new(cielo.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = .11
az = math.radians(125); el = math.radians(38); verso = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
s = bpy.data.objects.new("sole", bpy.data.lights.new("sole", "SUN")); sc.collection.objects.link(s); s.data.energy = 3.6; s.data.angle = .009; s.data.color = (1, .94, .85)
s.rotation_euler = verso.to_track_quat("Z", "Y").to_euler()
P = json.load(open(OUT / "ponti.json")); ASSE = np.array(P["asse"])
def gal(d, n=0, dz=0):
    v = [np.interp(d, np.linspace(0, P["LA"], len(ASSE)), ASSE[:, i]) for i in range(5)]; return Vector((v[0] + n * v[3], v[1] + n * v[4], v[2] + dz))
def sul(br, d, n=0, dz=0):
    ax, ay, ux, uy, L, za, zb, c = P[br]; t = d / L; return Vector((ax + d*ux + n*uy, ay + d*uy - n*ux, za*(1-t) + zb*t + 4*c*t*(1-t) + dz))
S0, S1, SM = P["S0"], P["S1"], min(P["profilo"], key=lambda r: r[2])[0]
def libero(d):          # nessun veicolo nei 45 m davanti alla telecamera
    t = np.concatenate([Z["V_" + k] for k in ("auto_bianca", "auto_rossa", "auto_blu", "auto_grigia")]); a = np.array([gal(d + q)[:2] for q in range(-8, 46, 3)])
    return np.hypot(t[:, None, 0] - a[None, :, 0], t[:, None, 1] - a[None, :, 1]).min() > 6
DG = next((d for d in np.arange(SM - 600, SM + 600, 10) if libero(d)), SM - 330)
VISTE = {  # posizione, bersaglio, focale, modo
    "panoramica": ((-2450, -3300, 1300), (330, 0, 0), 34, "reale"),
    "fondali": ((3300, -3300, 1700), (150, -600, -60), 36, "fondali"),
    "spaccato": (tuple(gal(SM + 60, 1500, 0)[:2]) + (720,), tuple(gal(SM + 60, 0, 0)[:2]) + (-30,), 24, "spaccato"),
    "spaccato_vicino": (tuple(gal(SM, 95, 62)), tuple(gal(SM + 25, 0, 12)), 26, "spaccato"),
    "in_galleria": (tuple(gal(DG, -.3, 2.6)), tuple(gal(DG + 60, -.2, 2.9)), 22, "reale"),
    "imbocco_palau": (tuple(gal(S0 - 62, 8, 17)), tuple(gal(S0 + 25, 0, 6)), 28, "reale"),
    "ponte_punta_chiara": (tuple(sul("B", 250, -430, 75)), tuple(sul("B", 480, 0, 2)), 30, "reale"),
    "dall_alto": ((0, -481, 8600), (0, -480, 0), 50, "fondali")}
def mostra(modo):
    for o in sc.objects:
        n = o.name.split("__")[0]; dentro = o.name.endswith("__in"); v = True
        if n in ("roccia", "acqua_taglio"): v = modo == "spaccato"
        elif n == "acqua_bordo": v = modo == "spaccato" and not dentro
        elif n in ("blocco", "base"): v = modo != "reale"
        elif n in ("mare_largo", "lontano"): v = modo == "reale"
        elif n == "mare": v = modo != "fondali"
        elif n in ("nave_blu", "vele", "auto_bianca", "auto_rossa", "vetri", "lampioni") and "__" in o.name: v = modo != "fondali"
        elif n == "nave_blu": v = modo != "fondali"
        if modo == "spaccato" and dentro: v = False
        o.hide_render = o.hide_viewport = not v
    if modo == "spaccato":
        b = MAT["mare"].node_tree.nodes["Principled BSDF"]; b.inputs["Alpha"].default_value = .5
for n, (p, q, f, _) in VISTE.items():
    c = bpy.data.objects.new(n, bpy.data.cameras.new(n)); sc.collection.objects.link(c); c.data.lens = f; c.data.clip_start = .5; c.data.clip_end = 400000
    c.location = p; c.rotation_euler = (Vector(q) - Vector(p)).to_track_quat("-Z", "Y").to_euler()
sc.camera = bpy.data.objects["panoramica"]
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 5; sc.cycles.use_adaptive_sampling = True
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080; sc.cycles.samples = 96
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - High Contrast"; sc.view_settings.exposure = -.05
if modo == "vista":
    n = arg[1]; mostra(VISTE[n][3]); sc.camera = bpy.data.objects[n]; sc.render.resolution_percentage = int(arg[2]) if len(arg) > 2 else 100
    if VISTE[n][3] != "reale":      # sfondo chiaro uniforme dietro al blocco
        lp = nt.nodes.new("ShaderNodeLightPath"); mx = nt.nodes.new("ShaderNodeMixShader"); ch = nt.nodes.new("ShaderNodeBackground"); ch.inputs[0].default_value = (.50, .66, .76, 1)
        nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0]); nt.links.new(bg.outputs[0], mx.inputs[1]); nt.links.new(ch.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], nt.nodes["World Output"].inputs[0])
    if n == "spaccato":             # altezze ingrandite 3 volte
        sc.render.resolution_y = 900
        for o in sc.objects:
            if o.type == "MESH": o.scale.z = 3
    if len(arg) > 3: sc.cycles.samples = int(arg[3])
    if n == "dall_alto": sc.render.resolution_x, sc.render.resolution_y = 1300, 1800
    if n == "in_galleria": sc.view_settings.exposure = .2; sc.cycles.max_bounces = 8
    sc.render.filepath = str(R / "docs" / f"{n}.png"); bpy.ops.render.render(write_still=True)
else:
    mostra("reale"); foto.pack(); largo.pack(); fondo.pack()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "galleria_maddalena.blend"), compress=True)
print("fatto")
