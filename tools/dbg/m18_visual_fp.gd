extends SceneTree
## M18 visual copy of fp_items_m16.gd: only the items named in a comma-separated list (2nd argument), at rest and
## also a close-up from the side of the fist (pose "side": a second camera next to the hand) to see whether an item
## sits in the hand or floats; prints each item's bounds in fist space.
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . -s tools/dbg/m18_visual_fp.gd -- OUT_DIR vine,pearl,stone
## M16 copy of fp_anim.gd: every held item. Debug: renders the local player's first-person view (scripts/player.gd) in scripted poses,
## without generating a world. Each shot sets player state, lets the smoothing settle with fixed
## time steps, then saves a PNG.
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . -s tools/dbg/fp_anim.gd -- OUT_DIR [name_filter]
## Shot names: <item>_<pose>. Poses: rest, walk, sprint, strafe, look, land, swim*, act_<kind>_<pct>,
## raw (view_holder pose given in the shot list).

var out := "/tmp/fp_items"
var filt := ""
var p: CharacterBody3D
var shots: Array = []
var idx := 0
var frame := 0

func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0: out = args[0]
	if args.size() > 1: filt = args[1]
	DirAccess.make_dir_recursive_absolute(out)
	var w := Node3D.new(); w.name = "World"; get_root().add_child(w)
	var env := WorldEnvironment.new(); var e := Environment.new()
	var sky := Sky.new(); var sm := ProceduralSkyMaterial.new()
	sm.sky_top_color = Color(0.3, 0.52, 0.8); sm.sky_horizon_color = Color(0.7, 0.8, 0.88)
	sm.ground_horizon_color = Color(0.7, 0.8, 0.88); sm.ground_bottom_color = Color(0.2, 0.35, 0.45)
	sky.sky_material = sm
	e.background_mode = Environment.BG_SKY; e.sky = sky
	e.ambient_light_source = Environment.AMBIENT_SOURCE_SKY; e.ambient_light_energy = 0.8
	e.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	env.environment = e; w.add_child(env)
	var sun := DirectionalLight3D.new(); sun.rotation = Vector3(-0.9, 0.7, 0); sun.light_energy = 1.2
	sun.shadow_enabled = true; w.add_child(sun)
	# sand floor and a few palms for context
	var fl := StaticBody3D.new(); w.add_child(fl)
	var cs := CollisionShape3D.new(); var bx := BoxShape3D.new(); bx.size = Vector3(200, 1, 200)
	cs.shape = bx; cs.position.y = -0.5; fl.add_child(cs)
	var fm := MeshInstance3D.new(); var pm := PlaneMesh.new(); pm.size = Vector2(200, 200)
	var mat := StandardMaterial3D.new(); mat.albedo_color = Color(0.86, 0.78, 0.6); pm.material = mat
	fm.mesh = pm; fl.add_child(fm)
	for i in 5:
		var palm := MeshInstance3D.new(); palm.mesh = get_root().get_node("Game").model_mesh("palm%d" % (i % 3))
		palm.position = Vector3(-8.0 + i * 4.5, 0, -9.0 - (i % 2) * 5.0); w.add_child(palm)
	var players := Node3D.new(); w.add_child(players)
	p = CharacterBody3D.new()
	P = load("res://scripts/player.gd")
	p.set_script(P)
	p.set("peer_id", 1)
	players.add_child(p)   # _ready runs once the root enters the tree, after _initialize
	for id in filt.split(","):
		shots.append([id, "rest"]); shots.append([id, "side"])
	print("fp_anim: %d shots -> %s" % [shots.size(), out])

func _set_held(id: String) -> void:
	p.inv.fill(null)
	if id != "": p.inv[0] = {"id": id, "n": 3 if id == "coconut" else 1}
	p.sel = 0
	p._on_slot_changed()

func _reset() -> void:
	p.velocity = Vector3.ZERO
	p.swimming = false; p.under = false
	p._fp_act_t = 0.0; p._fp_act = ""
	p._drawing = false; p._bow_draw = 0.0
	p.hook_state = "idle"; p.hook_charge = 0.0
	p._bob_t = 0.0
	p.rotation.y = 0.0; p.pitch = 0.0; p.cam.rotation.x = 0.0
	p._fp_prev_yaw = 0.0; p._fp_prev_pitch = 0.0
	p._fp_look = Vector2.ZERO; p._fp_land = 0.0; p._fp_land_v = 0.0
	p._fp_stroke = 0.0
	# stand on the floor
	p.global_position = Vector3(0, 0.05, 0)
	p.velocity = Vector3(0, -1, 0); p.move_and_slide()
	p.velocity = Vector3.ZERO

func _settle(n: int, dt := 1.0 / 60.0) -> void:
	for i in n:
		p._fp_update(dt)

func _apply(item: String, pose: String) -> void:
	_set_held(item)
	_reset()
	var parts := pose.split("_")
	match parts[0]:
		"rest":
			_settle(120)
		"side":
			_settle(120)
		"walk", "sprint", "strafe":
			var v := Vector3(0, 0, -P.WALK) if parts[0] == "walk" else Vector3(0, 0, -P.RUN) if parts[0] == "sprint" else Vector3(P.WALK, 0, 0)
			for i in 100:
				p.velocity = v
				p._bob_t += 1.0 / 60.0 * v.length() * 1.6
				p._fp_update(1.0 / 60.0)
		"look":
			# turning right and looking up
			for i in 20:
				p.rotation.y -= 0.05; p.pitch += 0.015; p.cam.rotation.x = p.pitch
				p._fp_update(1.0 / 60.0)
		"land":
			_settle(60)
			p._fp_air = true; p._fp_fall_v = -9.0
			_settle(7)
		"swim", "tread":
			p.swimming = true
			var ph := float(parts[1]) / 100.0
			var v2 := Vector3(0, 0, -P.SWIM) if parts[0] == "swim" else Vector3.ZERO
			for i in 200:
				p.velocity = v2
				p._fp_update(1.0 / 60.0)
			p._fp_stroke = ph
			p._fp_update(0.0001)
		"swimitem":
			p.swimming = true
			_settle(200)
		"charge":
			p.hook_state = "charging"; p.hook_charge = 1.0
			_settle(60)
		"draw":
			p._drawing = true; p._bow_draw = 1.0
			_settle(60)
		"act":
			_settle(60)
			var kind := parts[1]
			var pct := float(parts[2]) / 100.0
			var ln := 0.5
			p._fp_action(kind, ln)
			p._fp_act_t = ln * (1.0 - pct) + 0.0001
			p._fp_update(0.0001)

var P: Script
var side_cam: Camera3D

var _ready_done := false
func _process(_d: float) -> bool:
	if not _ready_done:
		_ready_done = true
		p.set_physics_process(false)
		p.set_process(false)
		p.inv.fill(null)
		return false
	if idx >= shots.size():
		return true
	if frame == 0:
		_apply(shots[idx][0], shots[idx][1])
		if side_cam: side_cam.queue_free(); side_cam = null
		if shots[idx][1] == "side" and p.view_holder:
			side_cam = Camera3D.new(); side_cam.fov = 30.0; side_cam.near = 0.01
			get_root().add_child(side_cam)
			var vh: Node3D = p.view_holder
			var c: Vector3 = vh.global_position
			side_cam.global_position = c + vh.global_transform.basis.x.normalized() * 0.45 + vh.global_transform.basis.y.normalized() * 0.08
			side_cam.look_at(c + vh.global_transform.basis.y.normalized() * 0.05, vh.global_transform.basis.y.normalized())
			side_cam.current = true
		elif p.cam: p.cam.current = true
		if p.view_item and p.view_item is MeshInstance3D:
			var vi: MeshInstance3D = p.view_item
			var ab: AABB = vi.transform * vi.mesh.get_aabb()
			print("M18FP %s item bounds in fist space: %s .. %s (centre %s)" % [shots[idx][0], ab.position, ab.end, ab.get_center()])
	frame += 1
	if frame == 5:
		var nm := "%s_%s" % [shots[idx][0] if shots[idx][0] != "" else "hand", shots[idx][1]]
		get_root().get_texture().get_image().save_png("%s/%s.png" % [out, nm])
		print("shot ", nm, "  vh=", p.view_holder.position, " ", p.view_holder.rotation_degrees, " cam=", p.cam.position, " roll=", rad_to_deg(p.cam.rotation.z))
		frame = 0
		idx += 1
	return false
