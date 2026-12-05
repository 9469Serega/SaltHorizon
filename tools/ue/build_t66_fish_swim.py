"""T66: real tail-wave swimming for fish. Rebuilds the World Position Offset of M_FishSwim:
a travelling wave along the body (head still, tail swinging), phase and strength come from
custom primitive data written by FSHSwimVisual (C++), so the beat follows the fish's speed.
Also sets per-species body size ranges on the fish Blueprints."""
import unreal
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
M = "/Game/SaltHorizon/Materials/M_FishSwim"
m = unreal.load_asset(M)

# drop the old WPO subgraph (everything that is not a texture/param feeding the surface)
keep_params = {"BaseColorTex", "NormalTex", "ORMTex"}
for e in list(mel.get_material_expressions(m)):
    try:
        pn = str(e.get_editor_property("parameter_name"))
    except Exception:
        pn = None
    if pn in keep_params:
        continue
    # keep nodes feeding non-WPO outputs: only texture samples are wired there in this material
    mel.delete_material_expression(m, e)

X0, Y0 = -1600, 600
def node(cls, x, y, **props):
    n = mel.create_material_expression(m, cls, X0 + x, Y0 + y)
    for k, v in props.items():
        n.set_editor_property(k, v)
    return n
def link(a, b, inp, out=""):
    assert mel.connect_material_expressions(a, out, b, inp), (a.get_name(), b.get_name(), inp)

wp = node(unreal.MaterialExpressionWorldPosition, 0, 0)
op = node(unreal.MaterialExpressionObjectPositionWS, 0, 80)
d = node(unreal.MaterialExpressionSubtract, 200, 40); link(wp, d, "A"); link(op, d, "B")
loc = node(unreal.MaterialExpressionTransform, 380, 40,
           transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_WORLD,
           transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_LOCAL)
link(d, loc, "")
lx = node(unreal.MaterialExpressionComponentMask, 560, 40, r=True, g=False, b=False, a=False); link(loc, lx, "")
half = node(unreal.MaterialExpressionScalarParameter, 560, 140, parameter_name="FishHalfLength", default_value=22.0)
u = node(unreal.MaterialExpressionDivide, 740, 60); link(lx, u, "A"); link(half, u, "B")
# envelope: 0.12 + 0.88 * saturate((0.4 - u) / 1.4)^2
c04 = node(unreal.MaterialExpressionConstant, 740, 160, r=0.4)
s1 = node(unreal.MaterialExpressionSubtract, 900, 140); link(c04, s1, "A"); link(u, s1, "B")
dv = node(unreal.MaterialExpressionDivide, 1040, 140, const_b=1.4); link(s1, dv, "A")
sat = node(unreal.MaterialExpressionSaturate, 1180, 140); link(dv, sat, "")
sq = node(unreal.MaterialExpressionMultiply, 1300, 140); link(sat, sq, "A"); link(sat, sq, "B")
env = node(unreal.MaterialExpressionLinearInterpolate, 1440, 140, const_a=0.12, const_b=1.0); link(sq, env, "Alpha")
# wave: sin(Phase - 2.6 * (1 - u))
one_minus = node(unreal.MaterialExpressionOneMinus, 900, 40); link(u, one_minus, "")
k = node(unreal.MaterialExpressionMultiply, 1040, 40, const_b=2.6); link(one_minus, k, "A")
phase = node(unreal.MaterialExpressionScalarParameter, 900, -80, parameter_name="SwimPhase", default_value=0.0,
             use_custom_primitive_data=True, primitive_data_index=0)
arg = node(unreal.MaterialExpressionSubtract, 1180, 0); link(phase, arg, "A"); link(k, arg, "B")
sn = node(unreal.MaterialExpressionSine, 1300, 0, period=6.283185); link(arg, sn, "")
# lateral = half * frac * ampScale * env * wave
frac = node(unreal.MaterialExpressionScalarParameter, 1300, 260, parameter_name="TailAmpFrac", default_value=0.13)
amp = node(unreal.MaterialExpressionScalarParameter, 1300, 340, parameter_name="SwimAmpScale", default_value=1.0,
           use_custom_primitive_data=True, primitive_data_index=1)
m1 = node(unreal.MaterialExpressionMultiply, 1460, 0); link(sn, m1, "A"); link(env, m1, "B")
m2 = node(unreal.MaterialExpressionMultiply, 1460, 260); link(half, m2, "A"); link(frac, m2, "B")
m3 = node(unreal.MaterialExpressionMultiply, 1600, 260); link(m2, m3, "A"); link(amp, m3, "B")
lat = node(unreal.MaterialExpressionMultiply, 1740, 80); link(m1, lat, "A"); link(m3, lat, "B")
zero = node(unreal.MaterialExpressionConstant, 1740, 200, r=0.0)
v2 = node(unreal.MaterialExpressionAppendVector, 1880, 120); link(zero, v2, "A"); link(lat, v2, "B")
v3 = node(unreal.MaterialExpressionAppendVector, 2000, 120); link(v2, v3, "A"); link(zero, v3, "B")
tw = node(unreal.MaterialExpressionTransform, 2140, 120,
          transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL,
          transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
link(v3, tw, "")
assert mel.connect_material_property(tw, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)

# surface pins still wired?
for prop in ("MP_BASE_COLOR", "MP_NORMAL", "MP_ROUGHNESS"):
    n = mel.get_material_property_input_node(m, getattr(unreal.MaterialProperty, prop))
    unreal.log_warning("T66: pin %s <- %s" % (prop, n.get_name() if n else None))
mel.recompile_material(m)
unreal.log_warning("T66: material saved=%s" % eal.save_asset(M, only_if_is_dirty=False))

SIZES = {"BP_Fish_Mackerel": (1.05, 1.4), "BP_Fish_Parrot": (1.25, 1.75), "BP_Fish_Snapper": (1.3, 1.85)}
for bp_name, (lo, hi) in SIZES.items():
    path = "/Game/SaltHorizon/Blueprints/" + bp_name
    bp = unreal.load_asset(path)
    cdo = unreal.get_default_object(bp.generated_class())
    cdo.set_editor_property("size_range", unreal.Vector2D(lo, hi))
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    unreal.log_warning("T66: %s size %s saved=%s" % (bp_name, cdo.get_editor_property("size_range"), eal.save_asset(path, only_if_is_dirty=False)))
