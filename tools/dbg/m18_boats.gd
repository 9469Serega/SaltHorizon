extends SceneTree
## M18 boats review renders: first-person paddling poses in a canoe (rest, catch, pull, cross-over, right side,
## looking down), standing on a raft with the paddle (hold, stroke), the canoe ghost, and third-person views of the
## canoe on the water with a remote paddler seated in it. Boots the real main scene (single player).
##   xvfb-run -a -s "-screen 0 1280x720x24" godot --path . --resolution 1280x720 -s tools/dbg/m18_boats.gd -- --single --seed=1337 --out=DIR [--only=a,b] [--main=PATH]
var main: Node
var out := "/tmp/m18_boats"
var only := []
var main_path := ""
var t := 0.0
var started := false
var pose := {}   # values forced on the local player every frame while a shot settles

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="): out = a.substr(6)
		if a.begins_with("--only="): only = a.substr(7).split(",")
		if a.begins_with("--main="): main_path = a.substr(7)
	DirAccess.make_dir_recursive_absolute(out)
	if main_path != "":   # another copy of main.gd (e.g. with a test section stubbed out)
		main = Node.new(); main.name = "Main"; main.set_script(load(main_path))
	else:
		main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _process(dt: float) -> bool:
	t += dt
	var w = main.get("world")
	if started and w != null and w.local_player != null:
		var p = w.local_player
		for k in pose: p.set(k, pose[k])
		if pose.has("pitch"): p.cam.rotation.x = pose["pitch"]
	if started: return false
	var hud = main.get("hud")
	if w == null or w.local_player == null or hud == null or hud.player == null or t < 6.0: return false
	started = true
	_run(w, hud)
	return false

func _shot(name: String) -> void:
	if not only.is_empty() and not name in only: return
	get_root().get_texture().get_image().save_png("%s/%s.png" % [out, name])
	print("M18SHOT ", name)
	# back to the same time of day for the next shot
	var game := get_root().get_node("Game")
	game.time_offset -= game.now() - t0

var t0 := 0.0

func _frames(n: int) -> void:
	for i in n: await process_frame

func _run(w, hud) -> void:
	var game := get_root().get_node("Game")
	var p = w.local_player
	game.time_offset += w.DAY_LENGTH * 0.12
	t0 = game.now()
	w.storm_override = 0.0
	for c in w.creatures.values():
		if c.kind == "shark": c.attack_cd = 999.0
	var raft = w.structures.values()[0]
	# the canoe goes in the water off the raft's side
	p.add_item("canoe", 1)
	p.add_item("paddle", 1)
	var sp: Dictionary = main._m18_free_water(raft.pos2, 6.0, 9.0)
	w.rq_canoe_place(sp["p"], float(sp["yaw"]))
	var c = null
	for s in w.structures.values():
		if s.m18_is_canoe(): c = s
	p.global_position = c.global_position + main._m18_side(c) * 1.3 + Vector3(0, -1.0, 0)
	await _frames(2)
	p.m18_sit(c)
	await _frames(10)
	print("M18SHOT seated %d seat %d" % [p.m18_seat_sid, p.m18_seat_i])
	# first person, seated
	var shots := [
		["fp_rest", Vector2.ZERO, -1.0, 0.0, 0.0, -0.22],
		["fp_catch_left", Vector2(1, 0), -1.0, 0.04, 1.0, -0.22],
		["fp_pull_left", Vector2(1, 0), -1.0, 0.42, 1.0, -0.22],
		["fp_exit_left", Vector2(1, 0), -1.0, 0.6, 1.0, -0.22],
		["fp_cross", Vector2(1, 0), -1.0, 0.8, 1.0, -0.22],
		["fp_catch_right", Vector2(1, 0), 1.0, 0.04, 1.0, -0.22],
		["fp_pull_right_down", Vector2(1, 0), 1.0, 0.4, 1.0, -0.7],
		["fp_rest_down", Vector2.ZERO, -1.0, 0.0, 0.0, -0.75],
	]
	for sh in shots:
		pose = {"m18_force_input": sh[1], "_m18_side": sh[2], "_m18_ph": 3.0 + float(sh[3]), "_m18_act": sh[4], "pitch": sh[5], "rotation": Vector3(0, c.yaw, 0)}
		await _frames(25)
		_shot(sh[0])
	# third person: a remote paddler on the back seat, seen from the side and from behind
	pose = {"m18_force_input": Vector2.ZERO, "pitch": -0.22}
	game.players[99] = {"name": "Гость", "color": 1}
	w._spawn_player_node(99)
	var g = w.players_node.get_node("99")
	w.canoe_seats(c.sid, 1, 99, 1)
	g.net_state(c.sid, Vector3.ZERO, 0.0, 0.0, 24, "paddle")
	var cam := Camera3D.new(); cam.fov = 60.0; cam.far = 1500.0
	w.add_child(cam)
	var views := [["tp_side", Vector3(3.6, 1.4, 0.6), Vector3(0, 0.6, 0.4)], ["tp_back", Vector3(1.2, 1.9, 5.0), Vector3(0, 0.5, -0.6)],
		["tp_wide", Vector3(-7.0, 4.0, 7.0), Vector3(0, 0.3, 0)], ["tp_front", Vector3(2.4, 1.0, -3.4), Vector3(0, 0.6, 0.6)]]
	for v in views:
		for f in 30:
			cam.global_position = c.m18_xf * (v[1] as Vector3)
			cam.look_at(c.m18_xf * (v[2] as Vector3))
			cam.current = true
			await process_frame
		_shot(v[0])
	# with nobody paddling, the remote paddler rests
	g.net_state(c.sid, Vector3.ZERO, 0.0, 0.0, 8, "paddle")
	for f in 20:
		cam.global_position = c.m18_xf * Vector3(3.6, 1.4, 0.6)
		cam.look_at(c.m18_xf * Vector3(0, 0.6, 0.4))
		await process_frame
	_shot("tp_side_rest")
	cam.current = false
	p.cam.current = true
	# standing on the raft with the paddle
	pose = {}
	p.m18_stand_up()
	w.canoe_seats(c.sid, 0, 99, 99)
	await _frames(3)
	p.global_position = raft.to_global(Vector3(-0.4, 0.8, 0.0))
	for i in p.inv.size():
		if p.inv[i] != null and p.inv[i]["id"] == "paddle": p._select(i)
	var d: Vector2 = (c.pos2 - raft.pos2).normalized().rotated(0.9)   # off the raft's side, away from the canoe
	pose = {"rotation": Vector3(0, atan2(-d.x, -d.y), 0), "pitch": -0.45}
	await _frames(30)
	_shot("fp_raft_hold")
	for k in [["fp_raft_catch", 0.3], ["fp_raft_pull", 0.62]]:
		pose["_m18_raft_t"] = p.M18_RAFT_LEN * (1.0 - float(k[1])) + 0.017   # one frame is taken off before it is drawn
		await _frames(12)
		_shot(k[0])
	pose.erase("_m18_raft_t")
	p._m18_raft_t = 0.0
	# holding the canoe: the ghost on the water
	w.canoe_seats(c.sid, 0, 0, 0)
	for i in p.inv.size():
		if p.inv[i] != null and p.inv[i]["id"] == "canoe": p._select(i)
	pose = {"rotation": Vector3(0, atan2(-d.x, -d.y) + 0.8, 0), "pitch": -0.32}
	await _frames(30)
	_shot("fp_ghost")
	print("M18SHOT done")
	quit()
