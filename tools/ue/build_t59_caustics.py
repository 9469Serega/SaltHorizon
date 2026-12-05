"""T59: underwater caustics on M_IslandTerrain: replace the coarse Voronoi web (T_Terrain_Caustics, 3.2 m cells)
with the animated FFT caustics flipbook from T57 (T_Ocean_Caustics_FB, 4x4 frames, 4 fps), two scales via Min."""
import unreal
mel = unreal.MaterialEditingLibrary
m = unreal.load_asset("/Game/SaltHorizon/Materials/M_IslandTerrain")
t_old = "T_Terrain_Caustics"
t_fb = unreal.load_asset("/Game/SaltHorizon/Textures/Water/T_Ocean_Caustics_FB")
exprs = mel.get_material_expressions(m)
L = lambda *a: unreal.log_warning("T59C: " + " ".join(str(x) for x in a))
samples = [e for e in exprs if isinstance(e, unreal.MaterialExpressionTextureSample) and e.get_editor_property("texture") and e.get_editor_property("texture").get_name() == t_old]
L("caustic samples", len(samples))
def consumers_of(node):
    out = []
    for e in exprs:
        try:
            ins = mel.get_inputs_for_material_expression(m, e)
        except Exception:
            continue
        for idx, i in enumerate(ins):
            if i == node:
                out.append((e, mel.get_material_expression_input_names(e)[idx]))
    return out
mx = None; consumers = []
for e in exprs:
    if isinstance(e, unreal.MaterialExpressionMax):
        ins = mel.get_inputs_for_material_expression(m, e)
        if len(ins) >= 2 and ins[0] in samples and ins[1] in samples:
            c = consumers_of(e)
            L("max cand", e.get_name(), "consumers", len(c))
            if c:
                mx, consumers = e, c
assert mx
samples = list(mel.get_inputs_for_material_expression(m, mx))[:2]
L("max", mx.get_name(), "consumers", [(c.get_name(), n) for c, n in consumers])
panners = [mel.get_inputs_for_material_expression(m, s)[0] for s in samples]  # input 0 = UVs
L("panners", [p.get_name() if p else None for p in panners])

def X(cls, x, y):
    return mel.create_material_expression(m, cls, x, y)

# frame offset (shared): frame = fmod(floor(time*4), 16); off = (fmod(frame,4), floor(frame/4))
tm = X(unreal.MaterialExpressionTime, -2000, -1500)
fps = X(unreal.MaterialExpressionMultiply, -1850, -1500); fps.set_editor_property("const_b", 4.0)
mel.connect_material_expressions(tm, "", fps, "A")
fl = X(unreal.MaterialExpressionFloor, -1700, -1500); mel.connect_material_expressions(fps, "", fl, "")
c16 = X(unreal.MaterialExpressionConstant, -1700, -1440); c16.set_editor_property("r", 16.0)
c4 = X(unreal.MaterialExpressionConstant, -1700, -1400); c4.set_editor_property("r", 4.0)
fr = X(unreal.MaterialExpressionFmod, -1550, -1500); mel.connect_material_expressions(fl, "", fr, "A"); mel.connect_material_expressions(c16, "", fr, "B")
col = X(unreal.MaterialExpressionFmod, -1400, -1520); mel.connect_material_expressions(fr, "", col, "A"); mel.connect_material_expressions(c4, "", col, "B")
rowd = X(unreal.MaterialExpressionDivide, -1400, -1460); rowd.set_editor_property("const_b", 4.0); mel.connect_material_expressions(fr, "", rowd, "A")
row = X(unreal.MaterialExpressionFloor, -1300, -1460); mel.connect_material_expressions(rowd, "", row, "")
off = X(unreal.MaterialExpressionAppendVector, -1200, -1500); mel.connect_material_expressions(col, "", off, "A"); mel.connect_material_expressions(row, "", off, "B")

scales = [1.0, 300.0 / 470.0]  # panner UVs are world/320 cm -> second sample bigger cells
new_samples = []
for k, (s, p) in enumerate(zip(samples, panners)):
    y = -1300 + k * 200
    src = p
    if scales[k] != 1.0:
        sc = X(unreal.MaterialExpressionMultiply, -1100, y); sc.set_editor_property("const_b", scales[k])
        mel.connect_material_expressions(p, "", sc, "A"); src = sc
    fc = X(unreal.MaterialExpressionFrac, -1000, y); mel.connect_material_expressions(src, "", fc, "")
    ad = X(unreal.MaterialExpressionAdd, -900, y); mel.connect_material_expressions(fc, "", ad, "A"); mel.connect_material_expressions(off, "", ad, "B")
    dv = X(unreal.MaterialExpressionDivide, -800, y); dv.set_editor_property("const_b", 4.0); mel.connect_material_expressions(ad, "", dv, "A")
    ns = X(unreal.MaterialExpressionTextureSample, -650, y)
    ns.set_editor_property("texture", t_fb)
    ns.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    mel.connect_material_expressions(dv, "", ns, "UVs")
    new_samples.append(ns)
mn = X(unreal.MaterialExpressionMin, -450, -1250)
mel.connect_material_expressions(new_samples[0], "R", mn, "A")
mel.connect_material_expressions(new_samples[1], "R", mn, "B")
boost = X(unreal.MaterialExpressionMultiply, -350, -1250); boost.set_editor_property("const_b", 3.6)
mel.connect_material_expressions(mn, "", boost, "A")
for c, name in consumers:
    mel.connect_material_expressions(boost, "", c, name)
for e in samples + [mx]:
    mel.delete_material_expression(m, e)
# slower panning: flipbook already animates
for p in panners:
    if isinstance(p, unreal.MaterialExpressionPanner):
        p.set_editor_property("speed_x", p.get_editor_property("speed_x") * 0.35)
        p.set_editor_property("speed_y", p.get_editor_property("speed_y") * 0.35)
mel.recompile_material(m)
unreal.EditorAssetLibrary.save_loaded_asset(m)
L("done")
