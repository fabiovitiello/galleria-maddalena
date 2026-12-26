"""Unisce modello, libreria 3D e pagina in un solo file HTML che funziona anche senza internet."""
import base64, gzip, json, pathlib
R = pathlib.Path(__file__).resolve().parent.parent; W = R / "web"
t = (W / "pagina.html").read_text("utf8"); P = json.loads((R / "output/ponti.json").read_text())
F = P["fatti"]; n = lambda v: f"{v:,.0f}".replace(",", ".")
for k, v in dict(GAL=n(round(F["galleria"], -1)), MARE=n(round(F["sottomare"], -1)), FON=f"{-F['fondale']:.0f}", MIN=f"{-F['strada_min']:.0f}", COP=f"{F['copertura']:.0f}", LB=n(P["B"][4])).items(): t = t.replace(f"@{k}@", v)
t = t.replace("@PONTI@", json.dumps(P, separators=(",", ":")))
for k, f in (("@THREE@", "three.min.js"), ("@GLTF@", "GLTFLoader.js"), ("@ORBIT@", "OrbitControls.js")):
    t = t.replace(k, (W / f).read_text("utf8").replace("</script", "<\\/script"))
t = t.replace("@GLB@", base64.b64encode(gzip.compress((R / "output/galleria_maddalena.glb").read_bytes(), 9)).decode())
o = R / "docs/galleria_maddalena.html"; o.write_text(t, "utf8"); print(o.name, o.stat().st_size // 1024, "KB")
