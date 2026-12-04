extends SceneTree
## M19 verification (works with the v18 game too: only generic fields are touched unless a shot needs M19 code).
##  --mode=perf : frame time / primitives / draw calls at fixed spots (seed 1337): under water on the reef of the
##                first beach/jungle island (the M19 "reef_wide" spot) and above water 40 m off its beach.
##  --mode=shots: canoe_island (first person seated in a canoe, a distant island: no turquoise rectangle),
##                jelly_dusk (a jellyfish bloom at dusk, M19 only).
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . --resolution 1600x900 -s tools/dbg/m19_verify.gd -- --single --new --slot=m19v --seed=1337 --mode=perf --out=DIR [--pre=before_] [--only=a,b]
## (with --path /tmp/claude-0/v18pkg and this file's absolute path it measures / renders the v18 game)
var main: Node
var out := "/tmp/m19_verify"
var pre := ""
var mode := "perf"
var only := []
var t := 0.0
var started := false
var hold := -1.0
var game: Node
var cam: Camera3D
var want_pos := Vector3.INF
var want_look := Vector3.ZERO
var pose := {}
var canoe = null
var canoe_yaw := 0.0
var sample := false
var dts: Array = []
var prims: Array = []
var draws: Array = []
var objs: Array = []
var _last_us := 0

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="): out = a.substr(6)
		if a.begins_with("--pre="): pre = a.substr(6)
		if a.begins_with("--mode="): mode = a.substr(7)
		if a.begins_with("--only="): only = a.substr(7).split(",")
	DirAccess.make_dir_recursive_absolute(out)
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _process(dt: float) -> bool:
	t += dt
	var w = main.get("world")
	if game == null: game = get_root().get_node_or_null("Game")
	if hold >= 0.0 and game: game.time_offset = hold - Time.get_ticks_msec() / 1000.0
	if cam != null and want_pos != Vector3.INF:
		cam.global_position = want_pos
		cam.look_at(want_look)
	if canoe != null and is_instance_valid(canoe):
		canoe.yaw = canoe_yaw; canoe.yaw_rate = 0.0; canoe.vel = Vector2.ZERO
	if started and w != null and w.local_player != null and not pose.is_empty():
		var p = w.local_player
		for k in pose: p.set(k, pose[k])
		if pose.has("pitch"): p.cam.rotation.x = pose["pitch"]
	var now_us := Time.get_ticks_usec()
	var wall := float(now_us - _last_us) / 1000000.0   # real frame time (dt is clamped to 8 physics steps on slow frames)
	_last_us = now_us
	if sample:
		dts.append(wall)
		prims.append(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME))
		draws.append(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME))
		objs.append(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_OBJECTS_IN_FRAME))
	if started: return false
	if w == null or w.local_player == null or main.get("hud") == null or t < 6.0: return false
	started = true
	_run(w)
	return false

func _physics_process(_dt: float) -> bool:
	if hold >= 0.0 and game: game.time_offset = hold - Time.get_ticks_msec() / 1000.0
	return false

func _want(n: String) -> bool:
	return only.is_empty() or n in only

func _shot(n: String) -> void:
	get_root().get_texture().get_image().save_png("%s/%s%s.png" % [out, pre, n])
	print("M19V shot ", pre, n)

func _frames(n: int) -> void:
	for i in n: await process_frame

func _secs(s: float) -> void:
	var t0 := Time.get_ticks_msec()
	while Time.get_ticks_msec() - t0 < int(s * 1000.0): await process_frame

static func _wt(day: int, phase: float) -> float:
	return (float(day) + phase - 0.3) * 1200.0

## A point on the island's slope at about depth -d along the ray from its centre at angle a (as m19_reef.gd).
func _at_depth(isl, a: float, d: float) -> Vector3:
	var dir := Vector3(cos(a), 0, sin(a))
	var r: float = isl.radius * 0.6
	while r < isl.extent():
		var p: Vector3 = isl.position + dir * r
		var h: float = isl.height_world(p.x, p.z)
		if h <= -d: return Vector3(p.x, h, p.z)
		r += 0.5
	return Vector3.ZERO

func _measure(name: String, pos: Vector3, look: Vector3, n: int) -> void:
	want_pos = pos; want_look = look
	await _secs(9.0)    # reefs stream in (worker thread), schools spawn, shaders compile
	await _frames(20)
	dts = []; prims = []; draws = []; objs = []
	sample = true
	await _frames(n)
	sample = false
	var s := dts.duplicate(); s.sort()
	var avg := 0.0
	for v in dts: avg += v
	avg /= maxf(dts.size(), 1)
	var pa := 0.0; var da := 0.0; var oa := 0.0
	for i in prims.size(): pa += prims[i]; da += draws[i]; oa += objs[i]
	pa /= maxf(prims.size(), 1); da /= maxf(prims.size(), 1); oa /= maxf(prims.size(), 1)
	print("M19V PERF %s%s avg %.1f ms median %.1f ms p90 %.1f ms | prims %.0f draws %.0f objects %.0f | %d frames, quality %d view %.2f" % [pre, name,
		avg * 1000.0, float(s[s.size() / 2]) * 1000.0, float(s[int(s.size() * 0.9)]) * 1000.0, pa, da, oa, dts.size(), int(game.quality), float(game.view_dist)])
	_shot("perf_" + name)

func _run(w) -> void:
	var p = w.local_player
	var hud = main.get("hud")
	w.storm_override = 0.0
	for c in w.creatures.values():
		if c.kind in ["shark", "hammerhead", "crocodile", "grouper", "octopus", "barracuda"]: c.set("attack_cd", 999.0)
	if w.get("m19_live") != null: w.m19_live = false   # (no natural blooms: same scene as v18 apart from the reef)
	hold = _wt(2, 0.5)
	var isl = w.islands[0]
	for i in w.islands:
		if i.biome in ["beach", "jungle"] and i.idx > 0: isl = i; break
	print("M19V island ", isl.idx, " ", isl.biome, " r ", isl.radius, " at ", isl.position)
	if mode == "perf":
		Engine.max_fps = 0
		DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
		p.process_mode = Node.PROCESS_MODE_DISABLED
		hud.visible = false
		cam = Camera3D.new(); cam.fov = 75.0; cam.far = 3000.0; cam.near = 0.05
		w.add_child(cam); cam.current = true
		var a := 2.2
		var s := _at_depth(isl, a, 7.0)
		var e := s + Vector3(cos(a), 0, sin(a)) * 6.0
		e.y = -3.0
		var split := "--split" in OS.get_cmdline_user_args()
		if not split: await _measure("reef_under", e, s + Vector3(0, 0.5, 0) - Vector3(cos(a), 0, sin(a)) * 6.0, 60)
		var a2 := 0.6
		var s2 := _at_depth(isl, a2, 5.0)
		var e2 := s2 + Vector3(cos(a2), 0, sin(a2)) * 3.0
		e2.y = -2.0
		if not split: await _measure("reef_under_b", e2, e2 + Vector3(-sin(a2), 0, cos(a2)) * 8.0 + Vector3(0, -2.5, 0), 60)
		var bp: Vector3 = isl.position + isl.beach_points[0]
		var od: Vector3 = (bp - isl.position); od.y = 0; od = od.normalized()
		var e3 := bp + od * 40.0; e3.y = 1.7
		await _measure("island_above", e3, isl.position + Vector3(0, 4.0, 0), 40 if split else 60)
		if split and w.get("m19_reef") != null:
			# where the time above water goes: the reef seen through the surface, the sea shader's depth map
			var reef := []
			for i2 in w.islands:
				for c in i2.get_children():
					if c is MultiMeshInstance3D and str(c.name).begins_with("M19Reef_"): reef.append(c)
			for c in reef: c.visible = false
			await _measure("island_above_noreef", e3, isl.position + Vector3(0, 4.0, 0), 40)
			for c in reef: c.visible = true
			var rl = w.m19_reef
			rl.set_process(false)
			w.ocean_mat.set_shader_parameter("bathy_n", 0)
			await _measure("island_above_nobathy", e3, isl.position + Vector3(0, 4.0, 0), 40)
			for c in reef: c.visible = false
			await _measure("island_above_noreef_nobathy", e3, isl.position + Vector3(0, 4.0, 0), 40)
		print("M19V done")
		quit()
		return
	# ---- shots
	if _want("canoe_island"):
		# an island 280 - 650 m away seen from a canoe on open water: the sea in front of it must not glow turquoise
		var raft = w.structures.values()[0]
		var target = null
		var bd := 1e9
		for il in w.islands:
			var d: float = Vector2(il.position.x - raft.global_position.x, il.position.z - raft.global_position.z).length()
			if d > 300.0 and d < 900.0 and absf(d - 450.0) < bd: bd = absf(d - 450.0); target = il
		if target == null: target = isl
		# the canoe 380 m off the target island, on the line to the raft, in deep water
		var dir: Vector3 = raft.global_position - target.position; dir.y = 0; dir = dir.normalized()
		var spot: Vector3 = target.position + dir * (target.extent() * 0.5 + 380.0)
		var sp: Dictionary = main._m18_free_water(Vector2(spot.x, spot.z), 0.0, 30.0)
		var sq: Vector2 = sp["p"]
		p.global_position = Vector3(sq.x, 0.5, sq.y)
		w.rq_canoe_place(sq, float(sp["yaw"]))
		for st in w.structures.values():
			if st.m18_is_canoe(): canoe = st
		canoe_yaw = canoe.yaw
		await _frames(3)
		p.global_position = canoe.global_position + main._m18_side(canoe) * 1.3 + Vector3(0, -1.0, 0)
		await _frames(2)
		p.m18_sit(canoe)
		await _frames(8)
		var to: Vector3 = target.position - canoe.global_position
		var yaw := atan2(-to.x, -to.z)
		canoe_yaw = yaw
		hud.visible = false
		for ph in [["canoe_island", 0.5], ["canoe_island_eve", 0.7]]:
			hold = _wt(2, float(ph[1]))
			pose = {"rotation": Vector3(0, yaw + 0.12, 0), "pitch": -0.04}
			await _secs(6.0)
			await _frames(10)
			print("M19V canoe at %s, island %d (%s) %.0f m" % [str(canoe.global_position), target.idx, target.biome, (target.position - canoe.global_position).length()])
			_shot(ph[0])
		pose = {}
		p.m18_stand_up()
		await _frames(3)
		hud.visible = true
	if _want("raft_side"):
		# the raft's half-sunk logs from a canoe's / swimmer's height, 14 m to one side, at noon (works with v18 too)
		hud.visible = false
		p.process_mode = Node.PROCESS_MODE_DISABLED
		cam = Camera3D.new(); cam.fov = 70.0; cam.far = 3000.0; cam.near = 0.05
		w.add_child(cam); cam.current = true
		var raft = w.structures.values()[0]
		hold = _wt(2, 0.5)
		var rc: Vector3 = raft.global_position
		var side: Vector3 = raft.global_transform.basis.x; side.y = 0; side = side.normalized()
		for v in [["raft_side", 14.0, 1.9], ["raft_side_low", 9.0, 0.9]]:
			want_pos = rc + side * float(v[1]) + Vector3(0, float(v[2]), 0)
			want_look = rc + Vector3(0, -0.2, 0)
			await _secs(4.0)
			await _frames(10)
			_shot(v[0])
		want_pos = Vector3.INF
	if _want("meadow") and w.get("m19_reef") != null:
		# a seagrass meadow away from the coral clusters, low over the sand at noon
		hud.visible = false
		p.process_mode = Node.PROCESS_MODE_DISABLED
		cam = Camera3D.new(); cam.fov = 75.0; cam.far = 3000.0; cam.near = 0.05
		w.add_child(cam); cam.current = true
		var bm := Vector4.ZERO
		var bisl = null
		var bscore := -1e9
		for il in w.islands:
			if not (il.biome in ["beach", "jungle"]): continue
			w.m19_reef.build_island(il)
			for m in il.m19_meadows:
				var mv: Vector4 = m
				var over := 0.0
				for c in il.m19_clusters:
					var cv: Vector4 = c
					var dd: float = Vector2(cv.x - mv.x, cv.z - mv.z).length() - absf(cv.w) - mv.w
					if dd < 3.0: over += 3.0 - dd
				var sc: float = mv.w * 2.0 - over * 1.5 - absf(mv.y + 2.6)
				if sc > bscore: bscore = sc; bm = mv; bisl = il
			if bisl != null and bscore > 8.0: break
		if bisl != null:
			var mc := Vector3(bm.x, bm.y, bm.z)
			var od: Vector3 = ((mc - bisl.position) * Vector3(1, 0, 1)).normalized()
			var side := Vector3(-od.z, 0, od.x)
			var e: Vector3 = mc + side * (bm.w + 1.5) + od * 1.0
			e.y = minf(w.terrain_height(e.x, e.z) + 0.9, -0.5)
			p.global_position = mc + Vector3(0, 0.5, 0)
			hold = _wt(2, 0.5)
			want_pos = e; want_look = mc - side * 2.0 + Vector3(0, -0.5, 0)
			await _secs(8.0)
			await _frames(10)
			print("M19V meadow on island %d (%s) at %s r %.1f score %.1f" % [bisl.idx, bisl.biome, str(mc), bm.w, bscore])
			_shot("meadow")
		want_pos = Vector3.INF
	if _want("jelly_dusk") and w.get("m19_clams") != null:
		hud.visible = false
		cam = Camera3D.new(); cam.fov = 70.0; cam.far = 3000.0; cam.near = 0.05
		w.add_child(cam); cam.current = true
		# deep water off the island
		var sea := Vector3.INF
		for k in 60:
			var q: Vector3 = isl.position + Vector3(1, 0, 0.3).normalized() * (isl.extent() * 0.6 + k * 4.0)
			if w.terrain_height(q.x, q.z) < -12.0: sea = Vector3(q.x, 0, q.z); break
		if sea == Vector3.INF: sea = isl.position + Vector3(isl.extent() + 40.0, 0, 0)
		# the (frozen) player close by, so the server keeps the bloom (it removes jellyfish far from every player)
		p.process_mode = Node.PROCESS_MODE_DISABLED
		p.global_position = sea + Vector3(0, -9.0, 14.0)
		for ph in [["jelly_dusk", 0.736], ["jelly_night", 0.85], ["jelly_above", 0.5]]:
			var tn := _wt(2, float(ph[1]))
			hold = tn
			var sd: Vector3 = (load("res://scripts/sky_fx.gd") as GDScript).sun_dir(tn)
			var toward := Vector3(sd.x, 0, sd.z).normalized()
			if toward.length() < 0.1: toward = Vector3(1, 0, 0)
			var side := Vector3(-toward.z, 0, toward.x)
			for k in 7:
				var home: Vector3 = sea + side * ((k - 3) * 1.1 + sin(k * 2.1) * 0.5) + toward * (cos(k * 1.7) * 1.6) + Vector3(0, -0.9 - 0.3 * (k % 3), 0)
				w.m19_jelly_spawn(w._alloc_id(), home, tn)
			await _frames(2)
			var mid := Vector3.ZERO
			var n := 0
			for c in w.creatures.values():
				if c.kind == "jellyfish" and c.m19_t0 == tn: mid += c.position; n += 1
			mid /= maxf(n, 1)
			print("M19V %s: %d jellyfish at %s" % [ph[0], n, str(mid)])
			# from below and to one side, looking up across the bloom towards the western sky's light
			want_pos = mid - toward * 6.5 + side * 0.8 + Vector3(0, -1.9, 0)
			want_look = mid + toward * 1.0 + Vector3(0, -0.5, 0)
			if ph[0] == "jelly_above":   # from a raft's height above the water, looking down at the bloom
				want_pos = mid - toward * 5.0 + Vector3(0, 2.6 - mid.y, 0)
				want_look = mid + Vector3(0, -0.3, 0)
			await _frames(12)
			for c in w.creatures.values():
				if c.kind == "jellyfish":
					var mi = c.get("_m19_mi")
					print("M19V jelly %d at %s mode %s vis %s in view %s dist %.1f terrain %.1f" % [c.cid, str(c.global_position), c.mode, str(mi != null and mi.is_visible_in_tree()),
						str(cam.is_position_in_frustum(c.global_position)), c.global_position.distance_to(cam.global_position), w.terrain_height(c.position.x, c.position.z)])
			_shot(ph[0])
			for c in w.creatures.values():
				if c.kind == "jellyfish": w.creature_remove(c.cid)
			await _frames(2)
	print("M19V done")
	quit()
