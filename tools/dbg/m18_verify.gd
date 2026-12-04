extends SceneTree
## M18 verification renders (user-facing): first person seated in the canoe paddling at noon, in the golden hour,
## at sunset and on a moonlit night; a remote paddler in the canoe against the sunset; the skills panel and the map
## opened in game; the night sky looking up from the canoe. Boots the real main scene (single player).
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . --resolution 1600x900 -s tools/dbg/m18_verify.gd -- --single --seed=1337 --out=DIR [--only=a,b]
const SKY := "res://scripts/sky_fx.gd"
var main: Node
var out := "/tmp/m18_verify"
var only := []
var t := 0.0
var started := false
var hold := -1.0         # world time held while a shot settles
var pose := {}           # values forced on the local player every frame while a shot settles
var sky: Script
var game: Node
var canoe = null
var canoe_yaw := 0.0

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="): out = a.substr(6)
		if a.begins_with("--only="): only = a.substr(7).split(",")
	DirAccess.make_dir_recursive_absolute(out)
	sky = load(SKY)
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _process(dt: float) -> bool:
	t += dt
	var w = main.get("world")
	if game == null: game = get_root().get_node_or_null("Game")
	if hold >= 0.0 and game: game.time_offset = hold - Time.get_ticks_msec() / 1000.0
	if canoe != null and is_instance_valid(canoe):
		canoe.yaw = canoe_yaw; canoe.yaw_rate = 0.0; canoe.vel = Vector2.ZERO   # the canoe stays put while a shot settles
		# a software frame takes ~1 s: the physics step that placed the hull ran a second after the held time, so
		# place it (and whoever sits in it) again at the held time the sea is drawn at
		if hold >= 0.0: canoe._m18_canoe_transform()
	if started and w != null and w.local_player != null:
		var p = w.local_player
		for k in pose: p.set(k, pose[k])
		if pose.has("pitch"): p.cam.rotation.x = pose["pitch"]
		if canoe != null and is_instance_valid(canoe) and p.m18_seat_sid == canoe.sid and p.m18_seat_i >= 0:
			p.global_position = canoe.m18_seat_xf(p.m18_seat_i).origin - Vector3(0.0, p.M18_SIT_DROP, 0.0)
		for g in w.players_node.get_children():
			if g != p and g.has_method("_m18_puppet_pose"): g._m18_puppet_pose(0.0)
	if started: return false
	var hud = main.get("hud")
	if w == null or w.local_player == null or hud == null or hud.player == null or t < 6.0: return false
	started = true
	_run(w, hud)
	return false

## The held time also during the physics steps (they place the hulls; a software frame takes ~1 s).
func _physics_process(_dt: float) -> bool:
	if hold >= 0.0 and game: game.time_offset = hold - Time.get_ticks_msec() / 1000.0
	return false

func _want(name: String) -> bool:
	return only.is_empty() or name in only

func _shot(name: String) -> void:
	get_root().get_texture().get_image().save_png("%s/%s.png" % [out, name])
	print("M18VERIFY shot ", name)

func _frames(n: int) -> void:
	for i in n: await process_frame

static func _wt(day: int, phase: float) -> float:
	return (float(day) + phase - 0.3) * 1200.0

func _phase_for(deg: float, evening: bool) -> float:
	var y := sin(deg_to_rad(deg)) / cos(sky.LAT)
	var h := asin(clampf(y, -1.0, 1.0))
	if evening: h = PI - h
	return fposmod(0.25 + h / TAU, 1.0)

static func _yaw_to(dir: Vector3) -> float:
	return atan2(-dir.x, -dir.z)

## Seated first-person paddling pose: input, stroke side, stroke progress, blend into the stroke, view pitch / yaw
## offset from the bow.
func _seat_pose(inp: Vector2, side: float, prog: float, act: float, pitch: float, yaw_off := 0.0) -> void:
	pose = {"m18_force_input": inp, "_m18_side": side, "_m18_ph": 3.0 + prog, "_m18_act": act, "pitch": pitch,
		"rotation": Vector3(0, canoe_yaw + yaw_off, 0)}

func _run(w, hud) -> void:
	var p = w.local_player
	w.storm_override = 0.0
	for c in w.creatures.values():
		if c.kind in ["shark", "hammerhead", "crocodile"]: c.set("attack_cd", 999.0)
	var raft = w.structures.values()[0]
	var isl = null
	var best := 1e9
	for i in w.islands:
		if i.beach_points.is_empty() or not (i.biome in ["beach", "jungle"]): continue
		var dd: float = Vector2(i.position.x - raft.pos2.x, i.position.z - raft.pos2.y).length()
		if dd < best: best = dd; isl = i
	if isl == null: isl = w.islands[0]
	# the canoe goes in the water off the raft's side, and we sit in its front seat
	p.add_item("canoe", 1)
	p.add_item("paddle", 1)
	var sp: Dictionary = main._m18_free_water(raft.pos2, 12.0, 18.0)   # far enough that a forced yaw never swings it into the raft
	var sq: Vector2 = sp["p"]
	p.global_position = Vector3(sq.x, p.global_position.y, sq.y)   # within placing reach of the spot
	w.rq_canoe_place(sq, float(sp["yaw"]))
	for s in w.structures.values():
		if s.m18_is_canoe(): canoe = s
	canoe_yaw = canoe.yaw
	p.global_position = canoe.global_position + main._m18_side(canoe) * 1.3 + Vector3(0, -1.0, 0)
	await _frames(2)
	p.m18_sit(canoe)
	await _frames(10)
	print("M18VERIFY seated %d seat %d island %s at %.0f m" % [p.m18_seat_sid, p.m18_seat_i, isl.biome, best])
	var to_isl := Vector3(isl.position.x - canoe.pos2.x, 0, isl.position.z - canoe.pos2.y).normalized()
	# a few islands found, so the chart has something on it
	var near := []
	for i in w.islands:
		near.append([Vector2(i.position.x - raft.pos2.x, i.position.z - raft.pos2.y).length(), i.idx])
	near.sort()
	for k in mini(6, near.size()): p.discovered[str(near[k][1])] = true
	# noon: paddling towards the nearest beach island
	hold = _wt(2, 0.5)
	canoe_yaw = _yaw_to(to_isl) + 0.25
	if _want("canoe_noon"):
		_seat_pose(Vector2(1, 0), -1.0, 0.04, 1.0, -0.16)
		await _frames(30)
		_shot("canoe_noon")
	if _want("canoe_noon_pull"):
		_seat_pose(Vector2(1, 0), 1.0, 0.4, 1.0, -0.2)
		await _frames(20)
		_shot("canoe_noon_pull")
	if _want("canoe_down"):   # looking down into the hull: dry, no sea surface inside
		_seat_pose(Vector2.ZERO, -1.0, 0.0, 0.0, -0.75)
		await _frames(20)
		_shot("canoe_down")
	if _want("lid_ab"):   # A/B of the water lid (debug): on, hidden, shown in red
		_seat_pose(Vector2.ZERO, -1.0, 0.0, 0.0, -0.75)
		var lid: MeshInstance3D = canoe.get_node_or_null("M18WaterLid")
		print("M18VERIFY lid ", lid, " xf ", lid.transform if lid else null, " aabb ", lid.mesh.get_aabb() if lid else null)
		await _frames(15)
		var tn: float = game.now()
		print("M18VERIFY t %.2f wtime %s amp %s | canoe y %.3f water at canoe %.3f | cam y %.3f | ocean at %s | seat top %.3f" % [tn,
			str(w.ocean_mat.get_shader_parameter("wtime")), str(w.ocean_mat.get_shader_parameter("amp_scale")), canoe.m18_xf.origin.y,
			Waves.height(canoe.pos2.x, canoe.pos2.y, tn), p.cam.global_position.y, str(w.ocean.global_position), canoe.m18_seat_xf(0).origin.y])
		_shot("lid_a_on")
		if lid: lid.visible = false
		await _frames(6)
		_shot("lid_b_off")
		w.ocean_mat.set_shader_parameter("debug_mode", 1.0)   # the sea in flat debug colours: any of it in the hull shows
		await _frames(6)
		_shot("lid_d_off_dbg")
		if lid: lid.visible = true
		await _frames(6)
		_shot("lid_e_on_dbg")
		w.ocean_mat.set_shader_parameter("debug_mode", 0.0)
		if lid:
			lid.visible = true
			var red := StandardMaterial3D.new(); red.albedo_color = Color(1, 0, 0, 0.5)
			red.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA; red.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			red.cull_mode = BaseMaterial3D.CULL_DISABLED
			lid.material_override = red
		await _frames(6)
		_shot("lid_c_red")
		if lid: lid.material_override = null
	if _want("side_dbg"):   # from the side at the water line, the sea in debug colours: where is the water on the hull?
		var cam1 := Camera3D.new(); cam1.fov = 50.0; cam1.far = 3000.0
		w.add_child(cam1)
		for dbg in [0.0, 1.0]:
			w.ocean_mat.set_shader_parameter("debug_mode", dbg)
			for f in 12:
				cam1.global_position = canoe.m18_xf * Vector3(3.5, 0.5, 0.0)
				cam1.look_at(canoe.m18_xf * Vector3(0, 0.25, 0.0))
				cam1.current = true
				await process_frame
			var tn2: float = game.now()
			var hs := []
			for lz in [-1.8, -0.9, 0.0, 0.9, 1.8]:
				var q: Vector3 = canoe.m18_xf * Vector3(0.4, 0.0, lz)
				hs.append("%.2f" % ((canoe.m18_xf.affine_inverse() * Vector3(q.x, Waves.height(q.x, q.z, tn2), q.z)).y))
			print("M18VERIFY side t %.2f water above keel along the hull (bow..stern) %s underwater %s node y %.3f xf y %.3f raft y %.3f" % [tn2, str(hs),
				str(w.ocean_mat.get_shader_parameter("underwater")), canoe.global_position.y, canoe.m18_xf.origin.y, w.structures.values()[0].global_position.y])
			_shot("side_dbg%d" % int(dbg))
		w.ocean_mat.set_shader_parameter("debug_mode", 0.0)
		cam1.current = false; p.cam.current = true; cam1.queue_free()
	if _want("canoe_tp_above"):   # from above and to the side: the sea right up to the hull, nothing hidden outside
		var cam0 := Camera3D.new(); cam0.fov = 55.0; cam0.far = 3000.0
		w.add_child(cam0)
		for f in 25:
			cam0.global_position = canoe.m18_xf * Vector3(2.6, 3.2, 2.2)
			cam0.look_at(canoe.m18_xf * Vector3(0, 0.3, -0.2))
			cam0.current = true
			await process_frame
		_shot("canoe_tp_above")
		cam0.current = false; p.cam.current = true; cam0.queue_free()
	# the skills window over the game (varied levels), then the chart
	if _want("skills_panel"):
		var keep: Dictionary = p.skill_xp.duplicate()
		p.skill_xp = {"fitness": 640.0, "swimming": 130.0, "hunting": 1480.0, "fishing": 330.0, "foraging": 2050.0, "crafting": 2700.0, "cooking": 60.0}
		_seat_pose(Vector2.ZERO, -1.0, 0.0, 0.0, -0.16)
		hud.m18_open_skills()
		await _frames(20)
		_shot("skills_panel")
		hud._set_menu(hud.skills_panel, false)
		p.skill_xp = keep
	if _want("map"):
		hud.toggle_map()
		await _frames(30)
		_shot("map")
		hud.toggle_map()
		await _frames(3)
	# golden hour (sun 12 deg up): paddling with the low sun ahead to the side
	var gh := _wt(2, _phase_for(12.0, true))
	hold = gh
	await _frames(3)
	var sd: Vector3 = sky.sun_dir(gh)
	if _want("canoe_golden"):
		canoe_yaw = _yaw_to(Vector3(sd.x, 0, sd.z)) + 0.55
		_seat_pose(Vector2(1, 0), -1.0, 0.42, 1.0, -0.1)
		await _frames(30)
		_shot("canoe_golden")
	# sunset (sun 3 deg up): resting with the paddle across the lap, looking into the sunset
	var ss := _wt(2, _phase_for(3.0, true))
	hold = ss
	await _frames(3)
	sd = sky.sun_dir(ss)
	if _want("canoe_sunset"):
		canoe_yaw = _yaw_to(Vector3(sd.x, 0, sd.z)) + 0.3
		_seat_pose(Vector2.ZERO, -1.0, 0.0, 0.0, 0.0)
		await _frames(30)
		_shot("canoe_sunset")
	if _want("canoe_sunset_stroke"):
		_seat_pose(Vector2(1, 0), 1.0, 0.04, 1.0, -0.06)
		await _frames(20)
		_shot("canoe_sunset_stroke")
	# third person: a remote paddler in the front seat, silhouetted against the sunset
	if _want("canoe_tp_sunset"):
		pose = {}
		p.m18_stand_up()
		await _frames(3)
		p.global_position = raft.to_global(Vector3(0, 1.0, 0))
		game.players[99] = {"name": "Гость", "color": 1}
		w._spawn_player_node(99)
		var g = w.players_node.get_node("99")
		w.canoe_seats(canoe.sid, 99, 0, 99)
		g.net_state(canoe.sid, Vector3.ZERO, 0.0, 0.0, 24, "paddle")
		var cam := Camera3D.new(); cam.fov = 55.0; cam.far = 3000.0
		w.add_child(cam)
		p.visible = false   # our own first-person hook would float over the raft in this outside view
		# camera on the far side of the canoe from the sun, low over the water
		var back := Vector3(-sd.x, 0, -sd.z).normalized()
		for f in 40:
			var cp: Vector3 = canoe.m18_xf.origin
			cam.global_position = cp + back * 5.2 + back.cross(Vector3.UP) * 1.8 + Vector3(0, 1.2, 0)
			cam.look_at(cp + Vector3(0, 0.7, 0) - back * 1.5)
			cam.current = true
			await process_frame
		_shot("canoe_tp_sunset")
		p.visible = true
		cam.current = false; p.cam.current = true; cam.queue_free()
		w.canoe_seats(canoe.sid, 0, 0, 0)
		w.players_node.get_node("99").queue_free()
		game.players.erase(99)
		await _frames(3)
		p.global_position = canoe.global_position + main._m18_side(canoe) * 1.3 + Vector3(0, -1.0, 0)
		await _frames(2)
		p.m18_sit(canoe)
		await _frames(10)
	# night: the moon ~15 deg high late in the night, its path on the sea ahead of the bow
	var ns := _wt(1, 0.0)
	for k in 60:
		var md2: Vector3 = sky.moon_dir(ns)
		if md2.y < sin(deg_to_rad(16.0)): break
		ns += 10.0
	var md: Vector3 = sky.moon_dir(ns)
	hold = ns
	if _want("canoe_night"):
		canoe_yaw = _yaw_to(Vector3(md.x, 0, md.z)) + 0.2
		_seat_pose(Vector2(1, 0), -1.0, 0.04, 1.0, 0.0)
		await _frames(30)
		_shot("canoe_night")
	# a new-moon night: looking up at the stars and the Milky Way from the canoe
	if _want("night_sky"):
		var nd := _wt(6, 0.0)
		hold = nd
		var sb: Basis = sky.star_basis(nd)
		var mw_n := Vector3(0.3, 0.55, 0.78).normalized()
		var u1 := mw_n.cross(Vector3(0, 0, 1)).normalized()
		var u2 := mw_n.cross(u1)
		var bd := Vector3.UP
		for k in 72:
			var a := TAU * k / 72.0
			var dd: Vector3 = sb.inverse() * (u1 * cos(a) + u2 * sin(a))
			if dd.y > 0.35 and dd.y < 0.6: bd = dd; break
		canoe_yaw = _yaw_to(Vector3(bd.x, 0, bd.z))
		_seat_pose(Vector2.ZERO, -1.0, 0.0, 0.0, asin(bd.y) - 0.05)
		await _frames(30)
		_shot("night_sky")
	print("M18VERIFY done")
	quit()
