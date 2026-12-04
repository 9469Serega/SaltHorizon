extends SceneTree
## M18 sky: frame-time A/B in one process (other processes on the machine affect both sides alike): the M18 sky
## shader against the v17 one (from the read-only v17 copy) at noon and on a new-moon night looking at the sky, and
## the morning mist pass on / off. Boots the real main scene (single player).
##   xvfb-run -a -s "-screen 0 1280x720x24" godot --path . --resolution 1280x720 -s tools/dbg/m18_sky_perf.gd -- --single --seed=1337
const V17_SKY := "/tmp/claude-0/v17pkg/shaders/sky.gdshader"
var main: Node
var t := 0.0
var started := false
var hold := -1.0
var pose := {}
var game: Node

func _initialize() -> void:
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _process(dt: float) -> bool:
	t += dt
	var w = main.get("world")
	if game == null: game = get_root().get_node_or_null("Game")
	if hold >= 0.0 and game: game.time_offset = hold - Time.get_ticks_msec() / 1000.0
	if started and w != null and w.local_player != null and pose.has("pos"):
		var p = w.local_player
		p.global_position = pose["pos"]; p.velocity = Vector3.ZERO
		p.rotation.y = pose["yaw"]; p.pitch = pose["pitch"]; p.cam.rotation.x = pose["pitch"]
	if started: return false
	if w == null or w.local_player == null or main.get("hud") == null or t < 6.0: return false
	started = true
	_run(w)
	return false

func _frames(n: int) -> void:
	for i in n: await process_frame

func _ms(n: int) -> float:
	await process_frame
	var t0 := Time.get_ticks_usec()
	for i in n: await process_frame
	return float(Time.get_ticks_usec() - t0) / 1000.0 / n

func _ab(w, label: String) -> void:
	var new_sh: Shader = w.sky_mat.shader
	var old_sh: Shader = load(V17_SKY)
	var res := {}
	for rep in 2:   # new, old, new, old: drifts in the machine's load average out
		for k in ["m18", "v17"]:
			w.sky_mat.shader = new_sh if k == "m18" else old_sh
			await _frames(4)
			res[k] = float(res.get(k, 0.0)) + await _ms(8) / 2.0
	w.sky_mat.shader = new_sh
	print("M18PERF %s: sky m18 %.0f ms, v17 %.0f ms per frame" % [label, res["m18"], res["v17"]])

func _run(w) -> void:
	w.storm_override = 0.0
	var raft: Node3D = w.structures.values()[0]
	var spot: Vector3 = raft.to_global(Vector3(1, 1.0, 1))
	hold = 1200.0 * (2.0 + 0.5 - 0.3)
	pose = {"pos": spot, "yaw": 0.4, "pitch": 0.35}
	await _frames(10)
	await _ab(w, "noon, looking up")
	hold = 1200.0 * (6.0 + 0.0 - 0.3)
	pose = {"pos": spot, "yaw": 2.0, "pitch": 0.45}
	await _frames(10)
	await _ab(w, "new-moon night, looking up")
	pose = {"pos": spot, "yaw": 2.0, "pitch": 0.0}
	await _frames(6)
	await _ab(w, "new-moon night, horizon")
	# mist pass on / off at dawn, looking over the sea
	hold = 1200.0 * (2.0 + 0.255 - 0.3)
	pose = {"pos": spot, "yaw": 0.4, "pitch": 0.0}
	await _frames(10)
	var fx = w.get("m18_sky")
	if fx:
		var on := 0.0
		var off := 0.0
		for rep in 2:
			on += await _ms(8) / 2.0
			fx.remove_child(fx.mist)
			await _frames(3)
			off += await _ms(8) / 2.0
			fx.add_child(fx.mist)
			await _frames(3)
		print("M18PERF dawn: mist on %.0f ms, off %.0f ms per frame (amount %.2f)" % [on, off, fx.mist_amount])
	print("M18PERF done")
	quit()
