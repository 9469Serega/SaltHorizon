extends SceneTree
## --- M18 skills: renders the real HUD skills window (scripts/hud.gd) over a simple lit beach scene with a
## stand-in player at a few skill levels, plus a level-up notice in the HUD corner.
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . -s tools/dbg/m18_skills_ui.gd -- OUT_DIR
const FAKE_PLAYER := """extends Node
var energy := 100.0
var warmth := 100.0
var fx_bleed := 0.0
var fx_food_poison := 0.0
var poison := 0.0
var m17_blur := 0.0
var m17_blink := 0.0
var dead := false
var skill_xp := {}
func m17_effects() -> Array:
	return []
"""
var out := "/tmp/m18_skills_ui"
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
	var sea := MeshInstance3D.new(); var sp := PlaneMesh.new(); sp.size = Vector2(800, 800)
	var smat := StandardMaterial3D.new(); smat.albedo_color = Color(0.1, 0.42, 0.5); smat.roughness = 0.15; sp.material = smat
	sea.mesh = sp; sea.position.y = -0.05; w.add_child(sea)
	var fm := MeshInstance3D.new(); var pm := PlaneMesh.new(); pm.size = Vector2(30, 14)
	var mat := StandardMaterial3D.new(); mat.albedo_color = Color(0.86, 0.78, 0.6); pm.material = mat
	fm.mesh = pm; fm.position = Vector3(0, 0, -4); w.add_child(fm)
	var cam := Camera3D.new(); cam.fov = 75; cam.position = Vector3(0, 1.62, 2); cam.rotation.x = -0.12
	w.add_child(cam); cam.current = true
	var gs := GDScript.new(); gs.source_code = FAKE_PLAYER; gs.reload()
	fake = Node.new(); fake.set_script(gs); get_root().add_child(fake)
	hud = CanvasLayer.new(); hud.set_script(load("res://scripts/hud.gd"))
	get_root().add_child(hud)
	hud.set_process(false)
	shots = [
		["fresh", {}],
		["mixed", {"fitness": 640.0, "swimming": 130.0, "hunting": 1480.0, "fishing": 330.0, "foraging": 2050.0, "crafting": 2700.0, "cooking": 60.0}],
		["notice", {"fishing": 290.0}],
	]

func _process(_dt: float) -> bool:
	if idx >= shots.size(): return true
	hud.set_process(false)   # only the skills window and the notices are driven here
	if frame == 0:
		fake.skill_xp = shots[idx][1]
		hud.player = fake
		hud.bars["health"][1].value = 82; hud.bars["food"][1].value = 64; hud.bars["water"][1].value = 71
		hud.bars["oxygen"][0].visible = false
		if shots[idx][0] == "notice":
			hud._set_menu(hud.skills_panel, false)
			hud.notify("+3 Доска")
			hud.notify("Навык «Рыбалка» повышен до 3")
			hud.m18_tint_last_note()
		else:
			hud.m18_open_skills()
	frame += 1
	if frame == 8:
		get_root().get_texture().get_image().save_png("%s/%s.png" % [out, shots[idx][0]])
		print("shot ", shots[idx][0])
		idx += 1
		frame = 0
	return false
