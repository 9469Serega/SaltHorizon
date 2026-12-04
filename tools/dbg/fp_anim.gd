extends SceneTree
## Debug: renders the local player's first-person view (scripts/player.gd) in scripted poses,
## without generating a world. Each shot sets player state, lets the smoothing settle with fixed
## time steps, then saves a PNG.
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . -s tools/dbg/fp_anim.gd -- OUT_DIR [name_filter]
## Shot names: <item>_<pose>. Poses: rest, walk, sprint, strafe, look, land, swim*, act_<kind>_<pct>,
## raw (view_holder pose given in the shot list).

var out := "/tmp/fp_anim"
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
	var items := ["axe", "spear", "hammer", "knife", "bow", "hook", "rod", "", "coconut", "cup_fresh"]
	for it in items:
		shots.append([it, "rest"])
	for it in ["axe", "spear", ""]:
		for pose in ["walk", "sprint", "strafe", "look", "land"]:
			shots.append([it, pose])
	for pct in [12, 24, 28, 32, 36, 40, 50, 75]: shots.append(["axe", "act_chop_%d" % pct])
	for pct in [24, 40, 52]: shots.append(["spear", "act_thrust_%d" % pct])
	for pct in [20, 40]: shots.append(["knife", "act_slash_%d" % pct])
	for pct in [18, 40]: shots.append(["", "act_punch_%d" % pct])
	for pct in [38]: shots.append(["", "act_pick_%d" % pct])
	for pct in [30, 45]: shots.append(["hammer", "act_place_%d" % pct])
	for pct in [36, 55]: shots.append(["coconut", "act_eat_%d" % pct])
	for pct in [36, 55]: shots.append(["cup_fresh", "act_drink_%d" % pct])
	for pct in [22]: shots.append(["hook", "act_cast_%d" % pct])
	shots.append(["hook", "charge"])
	shots.append(["bow", "draw"])
	for ph in [0, 15, 32, 50, 62, 72, 80, 88]: shots.append(["", "swim_%d" % ph])
	shots.append(["", "tread_0"]); shots.append(["", "tread_50"])
	shots.append(["axe", "swimitem"])
	if filt != "":
		var keep := []
		for s in shots:
			if filt in "%s_%s" % [s[0], s[1]]: keep.append(s)
		shots = keep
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
	frame += 1
	if frame == 5:
		var nm := "%s_%s" % [shots[idx][0] if shots[idx][0] != "" else "hand", shots[idx][1]]
		get_root().get_texture().get_image().save_png("%s/%s.png" % [out, nm])
		print("shot ", nm, "  vh=", p.view_holder.position, " ", p.view_holder.rotation_degrees, " cam=", p.cam.position, " roll=", rad_to_deg(p.cam.rotation.z))
		frame = 0
		idx += 1
	return false
