extends SceneTree
## M17 status effects: renders the real HUD (scripts/hud.gd) over a simple lit scene with a stand-in
## player, one shot per screen effect (bleeding, cold, food poisoning, exhausted blink) plus a clean one.
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . -s tools/dbg/status_m17.gd -- OUT_DIR
const FAKE_PLAYER := """extends Node
var energy := 100.0
var warmth := 100.0
var fx_bleed := 0.0
var fx_food_poison := 0.0
var poison := 0.0
var m17_blur := 0.0
var m17_blink := 0.0
var dead := false
var fx := []
func m17_effects() -> Array:
	return fx
"""
var out := "/tmp/status_m17"
var hud: CanvasLayer
var fake: Node
var shots: Array = []
var idx := 0
var frame := 0

func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0: out = args[0]
	DirAccess.make_dir_recursive_absolute(out)
	var w := Node3D.new(); get_root().add_child(w)
	var env := WorldEnvironment.new(); var e := Environment.new()
	var sky := Sky.new(); var sm := ProceduralSkyMaterial.new()
	sm.sky_top_color = Color(0.3, 0.52, 0.8); sm.sky_horizon_color = Color(0.7, 0.8, 0.88)
	sky.sky_material = sm
	e.background_mode = Environment.BG_SKY; e.sky = sky
	e.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	e.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	env.environment = e; w.add_child(env)
	var sun := DirectionalLight3D.new(); sun.rotation = Vector3(-0.9, 0.7, 0); w.add_child(sun)
	var fm := MeshInstance3D.new(); var pm := PlaneMesh.new(); pm.size = Vector2(400, 400)
	var mat := StandardMaterial3D.new(); mat.albedo_color = Color(0.85, 0.77, 0.58); pm.material = mat
	fm.mesh = pm; w.add_child(fm)
	for i in 7:
		var b := MeshInstance3D.new(); var bm := BoxMesh.new(); bm.size = Vector3(1.2, 1.5 + i * 0.4, 1.2)
		var m2 := StandardMaterial3D.new(); m2.albedo_color = Color.from_hsv(i / 7.0, 0.6, 0.85); bm.material = m2
		b.mesh = bm; b.position = Vector3(-6 + i * 2.0, bm.size.y / 2, -8 - (i % 3) * 2.0); w.add_child(b)
	var cam := Camera3D.new(); cam.fov = 75; cam.position = Vector3(0, 1.62, 0); cam.rotation.x = -0.12
	w.add_child(cam); cam.current = true
	var gs := GDScript.new(); gs.source_code = FAKE_PLAYER; gs.reload()
	fake = Node.new(); fake.set_script(gs); get_root().add_child(fake)
	hud = CanvasLayer.new(); hud.set_script(load("res://scripts/hud.gd"))
	get_root().add_child(hud)
	hud.set_process(false)
	shots = [
		["clean", {}],
		["bleed", {"fx_bleed": 50.0, "fx": ["bleed", "fracture"]}],
		["cold", {"warmth": 6.0, "fx": ["cold", "tired"], "energy": 18.0}],
		["sick", {"fx_food_poison": 100.0, "fx": ["food_poison", "venom", "wet"], "poison": 10.0}],
		["blink", {"energy": 8.0, "m17_blink": 0.55, "m17_blur": 0.8, "fx": ["tired"]}],
		["all", {"fx_bleed": 50.0, "warmth": 30.0, "energy": 20.0, "fx": ["bleed", "food_poison", "venom", "fracture", "cold", "tired"]}],
	]

func _setup(d: Dictionary) -> void:
	for k in ["energy", "warmth", "fx_bleed", "fx_food_poison", "poison", "m17_blur", "m17_blink"]:
		fake.set(k, d.get(k, 100.0 if k in ["energy", "warmth"] else 0.0))
	fake.fx = d.get("fx", [])
	hud.player = fake
	hud.bars["health"][1].value = 64; hud.bars["food"][1].value = 70; hud.bars["water"][1].value = 55
	hud.bars["oxygen"][0].visible = false

func _process(dt: float) -> bool:
	if idx >= shots.size(): return true
	hud.set_process(false)   # only the M17 part of the HUD is driven here
	if frame == 0: _setup(shots[idx][1])
	hud._m17_kb = 1.0 if fake.fx_bleed > 0.0 else 0.0
	hud._m17_kc = clampf((50.0 - fake.warmth) / 50.0, 0.0, 1.0)
	hud._m17_ks = 1.0 if fake.fx_food_poison > 0.0 else 0.0
	hud._m17_t = 0.357 - dt   # heartbeat at its peak
	hud._m17_update_status(dt)
	frame += 1
	if frame == 8:
		get_root().get_texture().get_image().save_png("%s/%s.png" % [out, shots[idx][0]])
		print("shot ", shots[idx][0])
		idx += 1
		frame = 0
	return false
