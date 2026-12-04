extends SceneTree
## M19 spyglass / remote poses renders: the spyglass in first person (at rest, coming up, at the eye on an island far
## away, from a canoe), a remote player ("Гость") in third person: paddling in the canoe (catch, pull, rest), swimming
## (breaststroke, treading water), looking through the spyglass standing and seated, standing idle with and without an
## item; the map and the skills window at the current window size. Boots the real main scene (single player).
##   xvfb-run -a -s "-screen 0 1600x900x24" godot --path . --resolution 1600x900 -s tools/dbg/m19_spy.gd -- --single --seed=1337 --out=DIR [--only=a,b]
var main: Node
var out := "/tmp/m19_spy"
var only := []
var t := 0.0
var started := false
var hold := -1.0
var pose := {}           # values forced on the local player every frame while a shot settles
var gpose := {}          # values forced on the guest puppet
var game: Node
var canoe = null
var canoe_yaw := 0.0
var guest = null

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="): out = a.substr(6)
		if a.begins_with("--only="): only = a.substr(7).split(",")
	DirAccess.make_dir_recursive_absolute(out)
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)
	RenderingServer.frame_pre_draw.connect(_pre_draw)

## Right before drawing (after every node processed this frame): the guest's forced values, its pose again at dt 0.
func _pre_draw() -> void:
	if guest == null or not is_instance_valid(guest) or gpose.is_empty(): return
	for k in gpose: guest.set(k, gpose[k])
	guest._m18_puppet_pose(0.0)
	guest._m19p_puppet_pose(0.0)

func _process(dt: float) -> bool:
	t += dt
	var w = main.get("world")
	if game == null: game = get_root().get_node_or_null("Game")
	if hold >= 0.0 and game: game.time_offset = hold - Time.get_ticks_msec() / 1000.0
	if canoe != null and is_instance_valid(canoe):
		canoe.yaw = canoe_yaw; canoe.yaw_rate = 0.0; canoe.vel = Vector2.ZERO
		if hold >= 0.0: canoe._m18_canoe_transform()
	if started and w != null and w.local_player != null:
		var p = w.local_player
		for k in pose: p.set(k, pose[k])
		if pose.has("pitch"): p.cam.rotation.x = pose["pitch"]
		if canoe != null and is_instance_valid(canoe) and p.m18_seat_sid == canoe.sid and p.m18_seat_i >= 0:
			p.global_position = canoe.m18_seat_xf(p.m18_seat_i).origin - Vector3(0.0, p.M18_SIT_DROP, 0.0)
	if started: return false
	var hud = main.get("hud")
	if w == null or w.local_player == null or hud == null or hud.player == null or t < 6.0: return false
	started = true
	_run(w, hud)
	return false

func _physics_process(_dt: float) -> bool:
	if hold >= 0.0 and game: game.time_offset = hold - Time.get_ticks_msec() / 1000.0
	return false

func _want(name: String) -> bool:
	return only.is_empty() or name in only

func _shot(name: String) -> void:
	get_root().get_texture().get_image().save_png("%s/%s.png" % [out, name])
	print("M19SPY shot ", name)

func _frames(n: int) -> void:
	for i in n: await process_frame

static func _wt(day: int, phase: float) -> float:
	return (float(day) + phase - 0.3) * 1200.0

static func _yaw_to(dir: Vector3) -> float:
	return atan2(-dir.x, -dir.z)

## A camera looking at `at` from `from` (world), held for n frames. With `follow` (a drifting raft) both points are
## taken where they were on it when the shot was set up.
func _tp(w, from: Vector3, at: Vector3, n: int, fov := 40.0, follow: Node3D = null) -> Camera3D:
	var cam := Camera3D.new(); cam.fov = fov; cam.far = 3000.0; cam.near = 0.05
	w.add_child(cam)
	var lf := follow.to_local(from) if follow else from
	var la := follow.to_local(at) if follow else at
	for f in n:
		cam.global_position = follow.to_global(lf) if follow else from
		cam.look_at(follow.to_global(la) if follow else at)
		cam.current = true
		await process_frame
	return cam

func _end_tp(w, cam: Camera3D) -> void:
	cam.current = false
	w.local_player.cam.current = true
	cam.queue_free()

func _run(w, hud) -> void:
	var p = w.local_player
	w.storm_override = 0.0
	for c in w.creatures.values():
		if c.kind in ["shark", "hammerhead", "crocodile"]: c.set("attack_cd", 999.0)
	var raft = w.structures.values()[0]
	hold = _wt(2, 0.45)
	p.add_item("spyglass", 1)
	p.add_item("paddle", 1)
	p.add_item("axe", 1)
	for i in p.inv.size():
		if p.inv[i] != null and p.inv[i]["id"] == "spyglass": p.sel = i
	p._on_slot_changed()
	# an island 500..1100 m off, not yet charted
	var target = null
	var bd := 1e9
	for isl in w.islands:
		var d: float = Vector2(isl.position.x - p.global_position.x, isl.position.z - p.global_position.z).length()
		if d > 500.0 and d < 1100.0 and not p.discovered.has(str(isl.idx)) and absf(d - 800.0) < bd:
			bd = absf(d - 800.0); target = isl
	print("M19SPY target island ", target.idx if target else -1, " ", target.biome if target else "", " at %.0f m" % bd)
	var eye: Vector3 = p.cam.global_position
	var aim_yaw := 0.0
	var aim_pitch := 0.0
	if target:
		var to: Vector3 = target.position + Vector3(0, target.peak * 0.35, 0) - eye
		aim_yaw = _yaw_to(Vector3(to.x, 0, to.z))
		aim_pitch = atan2(to.y, Vector2(to.x, to.z).length())
	# --- first person
	if _want("fp_rest"):
		pose = {"rotation": Vector3(0, aim_yaw + 0.5, 0), "pitch": -0.12, "m19s_hold": 0.0}
		await _frames(25)
		_shot("fp_rest")
	if _want("fp_raise"):
		pose = {"rotation": Vector3(0, aim_yaw, 0), "pitch": aim_pitch, "m19s_hold": 0.3}
		await _frames(20)
		_shot("fp_raise")
	if _want("fp_raise2"):
		pose = {"rotation": Vector3(0, aim_yaw, 0), "pitch": aim_pitch, "m19s_hold": 0.5}
		await _frames(20)
		_shot("fp_raise2")
	if _want("fp_zoom"):
		pose = {"rotation": Vector3(0, aim_yaw, 0), "pitch": aim_pitch, "m19s_force": true, "m19s_hold": -1.0}
		await _frames(4)
		var t0 := Time.get_ticks_msec()
		while Time.get_ticks_msec() - t0 < 700: await process_frame
		pose["m19s_hold"] = 1.0
		await _frames(15)
		print("M19SPY zoom fov %.1f prog %.2f info '%s' key %s" % [p.cam.fov, p.m19s_prog, p.m19s_info, p.m19s_key])
		_shot("fp_zoom")
		pose["m19s_hold"] = -1.0
		t0 = Time.get_ticks_msec()
		while Time.get_ticks_msec() - t0 < 2500: await process_frame
		pose["m19s_hold"] = 1.0
		await _frames(3)
		print("M19SPY zoom done: discovered %s info '%s'" % [str(p.discovered.has(str(target.idx)) if target else false), p.m19s_info])
		_shot("fp_zoom_found")
		pose = {"m19s_force": false, "m19s_hold": -1.0}
		await _frames(10)
	# the canoe off the raft side (puppet shots and the seated spyglass)
	var sp: Dictionary = main._m18_free_water(raft.pos2, 12.0, 18.0)
	var sq: Vector2 = sp["p"]
	p.global_position = Vector3(sq.x, p.global_position.y, sq.y)
	w.rq_canoe_place(sq, float(sp["yaw"]))
	for s in w.structures.values():
		if s.m18_is_canoe(): canoe = s
	canoe_yaw = canoe.yaw
	if _want("fp_canoe_zoom"):
		p.global_position = canoe.global_position + main._m18_side(canoe) * 1.3 + Vector3(0, -1.0, 0)
		await _frames(2)
		p.m18_sit(canoe)
		await _frames(8)
		canoe_yaw = aim_yaw
		pose = {"rotation": Vector3(0, aim_yaw, 0), "pitch": aim_pitch, "m19s_hold": 0.4}
		await _frames(15)
		_shot("fp_canoe_raise")
		pose["m19s_hold"] = 1.0
		await _frames(12)
		_shot("fp_canoe_zoom")
		pose = {"m19s_hold": -1.0, "m19s_force": false}
		await _frames(5)
		p.m18_stand_up()
		await _frames(3)
	# --- third person: the guest
	pose = {}
	p.global_position = raft.to_global(Vector3(0, 1.0, 0))
	p.visible = false
	game.players[99] = {"name": "Гость", "color": 1}
	w._spawn_player_node(99)
	guest = w.players_node.get_node("99")
	await _frames(2)
	var tn: float = game.now()
	var cx: Transform3D = canoe.m18_xf
	var fwd: Vector3 = -cx.basis.z
	var side: Vector3 = cx.basis.x
	if _want("tp_canoe"):
		w.canoe_seats(canoe.sid, 99, 0, 99)
		var seat: Vector3 = canoe.m18_seat_xf(0).origin
		for ph in [["catch", 0.02, 24], ["pull", 0.4, 24], ["air", 0.75, 24], ["rest", 0.0, 8]]:
			guest.net_state(canoe.sid, Vector3.ZERO, 0.0, -0.1, int(ph[2]), "paddle")
			gpose = {"_m18_r_ph": 4.0 + float(ph[1]), "_m18_r_act": 0.0 if ph[0] == "rest" else 1.0}
			var c1: Camera3D = await _tp(w, seat + side * 2.6 + fwd * 0.6 + Vector3(0, 0.9, 0), seat + Vector3(0, 0.55, 0), 18)
			_shot("tp_canoe_%s_side" % ph[0])
			_end_tp(w, c1)
			var c2: Camera3D = await _tp(w, seat + fwd * 2.8 - side * 1.1 + Vector3(0, 1.1, 0), seat + Vector3(0, 0.55, 0), 12)
			_shot("tp_canoe_%s_front" % ph[0])
			_end_tp(w, c2)
		# seated, the spyglass up
		guest.net_state(canoe.sid, Vector3.ZERO, 0.0, 0.05, 8 | 32, "paddle")
		gpose = {"_m18_r_ph": 4.0, "_m18_r_act": 0.0}
		var c3: Camera3D = await _tp(w, seat + fwd * 2.4 - side * 1.6 + Vector3(0, 1.0, 0), seat + Vector3(0, 0.6, 0), 18)
		_shot("tp_canoe_spy")
		_end_tp(w, c3)
		gpose = {}
		w.canoe_seats(canoe.sid, 0, 0, 0)
		guest.net_state(0, Vector3(0, -100, 0), 0.0, 0.0, 0, "")
		await _frames(3)
	# swimming: in open water past the canoe, away from the raft
	var away: Vector3 = canoe.global_position - raft.global_position
	away.y = 0.0
	var wp: Vector3 = canoe.global_position + away.normalized() * 6.0
	if _want("tp_swim"):
		var surf: float = Waves.height(wp.x, wp.z, tn)
		var gp := Vector3(wp.x, surf - 1.25, wp.z)
		for sw in [["move_glide", 2.5, 0.0], ["move_pull", 2.5, 0.46], ["move_recover", 2.5, 0.62], ["tread", 0.0, 0.25]]:
			guest.net_state(0, gp, _yaw_to(fwd), 0.0, 1, "")
			gpose = {"m19p_speed": float(sw[1]), "m19p_hold": float(sw[2])}
			var c4: Camera3D = await _tp(w, gp + side * 3.2 + fwd * 0.4 + Vector3(0, 1.8, 0), gp + Vector3(0, 1.0, 0) + fwd * 0.3, 20)
			_shot("tp_swim_%s_side" % sw[0])
			_end_tp(w, c4)
			var c5: Camera3D = await _tp(w, gp + fwd * 3.4 + side * 1.0 + Vector3(0, 1.6, 0), gp + Vector3(0, 1.1, 0), 10)
			_shot("tp_swim_%s_front" % sw[0])
			_end_tp(w, c5)
		gpose = {}
	# standing on the raft: idle, holding an axe, the spyglass up
	if _want("tp_stand"):
		var rp: Vector3 = raft.to_global(Vector3(2.0, 0.0, 2.0))
		var lp: Vector3 = raft.to_local(rp)
		var ry: float = _yaw_to(fwd) - raft.global_rotation.y
		var rf: Vector3 = Basis(Vector3.UP, _yaw_to(fwd)) * Vector3(0, 0, -1)
		var rs: Vector3 = Basis(Vector3.UP, _yaw_to(fwd)) * Vector3(1, 0, 0)
		for st in [["idle", 0, ""], ["axe", 0, "axe"], ["spy", 32, "spyglass"]]:
			guest.net_state(raft.sid, lp, ry, 0.03, int(st[1]), str(st[2]))
			rp = raft.to_global(lp)
			var c6: Camera3D = await _tp(w, rp + rf * 2.6 + rs * 1.2 + Vector3(0, 1.6, 0), rp + Vector3(0, 1.2, 0), 18, 40.0, raft)
			_shot("tp_stand_%s_front" % st[0])
			_end_tp(w, c6)
			var c7: Camera3D = await _tp(w, rp + rs * 4.2 + Vector3(0, 1.4, 0), rp + Vector3(0, 1.2, 0), 10, 40.0, raft)
			_shot("tp_stand_%s_side" % st[0])
			_end_tp(w, c7)
	# at the raft's helm (the start raft's helm, or one put on its deck), seen from behind and from the side
	if _want("tp_helm"):
		var hk := ""
		for k in raft.pieces:
			if raft.pieces[k]["kind"] == "helm": hk = k
		if hk == "":
			for cand in [Vector3i(0, 0, 0), Vector3i(2, 0, 0), Vector3i(0, 0, 2), Vector3i(-2, 0, 0)]:
				var ck: String = raft.key_of(cand.x, cand.y, cand.z, "o")
				if not raft.pieces.has(ck):
					raft.set_piece(ck, "helm", 0, 80.0, {})
					hk = ck
					break
		raft.controller = 99
		for hh in [["", 0], ["spy", 32]]:
			var hx: Transform3D = raft.global_transform * raft.piece_transform(hk, int(raft.pieces[hk]["rot"]))
			var hf: Vector3 = hx.basis * Vector3(0, 0, -1)
			var hs: Vector3 = hx.basis * Vector3(1, 0, 0)
			var stand: Vector3 = hx * Vector3(0.25, 0.0, 1.3)   # took the helm from a step off the spot
			guest.net_state(raft.sid, raft.to_local(stand), _yaw_to(hf + hs * 0.6) - raft.global_rotation.y, -0.05, int(hh[1]), "spyglass" if hh[0] == "spy" else "")
			guest._m19p_helm_t = 0.0
			var c8: Camera3D = await _tp(w, hx.origin + hs * 2.4 + hf * 1.6 + Vector3(0, 1.7, 0), hx.origin + hx.basis * Vector3(0, 1.1, 0.6), 18, 40.0, raft)
			_shot("tp_helm%s_front" % ("_" + str(hh[0]) if hh[0] != "" else ""))
			_end_tp(w, c8)
			if hh[0] == "":
				var c9: Camera3D = await _tp(w, hx.origin - hs * 2.2 - hf * 2.6 + Vector3(0, 1.9, 0), hx.origin + hx.basis * Vector3(0, 1.1, 0.5), 10, 40.0, raft)
				_shot("tp_helm_back")
				_end_tp(w, c9)
		raft.controller = 0
	p.visible = true
	# --- the map and the skills window at this window size
	if _want("ui"):
		var keep: Dictionary = p.skill_xp.duplicate()
		p.skill_xp = {"fitness": 640.0, "swimming": 130.0, "hunting": 1480.0, "fishing": 330.0, "foraging": 2050.0, "crafting": 2700.0, "cooking": 60.0}
		pose = {"rotation": Vector3(0, aim_yaw + 0.8, 0), "pitch": -0.1}
		hud.m18_open_skills()
		await _frames(15)
		var vs: Vector2 = get_root().get_visible_rect().size
		_shot("ui_skills_%dx%d" % [int(vs.x), int(vs.y)])
		hud._set_menu(hud.skills_panel, false)
		p.skill_xp = keep
		var near := []
		for i in w.islands:
			near.append([Vector2(i.position.x - raft.pos2.x, i.position.z - raft.pos2.y).length(), i.idx])
		near.sort()
		for k in mini(6, near.size()): p.discovered[str(near[k][1])] = true
		hud.toggle_map()
		await _frames(25)
		_shot("ui_map_%dx%d" % [int(vs.x), int(vs.y)])
		hud.toggle_map()
		hud._set_menu(hud.pause_panel, true)
		await _frames(8)
		_shot("ui_pause_%dx%d" % [int(vs.x), int(vs.y)])
		hud._set_menu(hud.pause_panel, false)
	print("M19SPY done")
	quit()
