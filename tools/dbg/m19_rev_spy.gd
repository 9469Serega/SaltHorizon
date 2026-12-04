extends SceneTree
## M19 review: the spyglass wreck charting from 210 m off, for every wreck of a world (headless diagnostics).
##   godot --headless --path . -s tools/dbg/m19_rev_spy.gd -- --single --seed=N
var main: Node
var t := 0.0
var started := false

func _initialize() -> void:
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _process(dt: float) -> bool:
	t += dt
	if started: return false
	var w = main.get("world")
	var hud = main.get("hud")
	if w == null or w.local_player == null or hud == null or hud.player == null or t < 4.0: return false
	started = true
	_run(w)
	return false

func _aim(p, at: Vector3) -> void:
	var to: Vector3 = at - p.cam.global_position
	p.rotation.y = atan2(-to.x, -to.z)
	p.pitch = atan2(to.y, Vector2(to.x, to.z).length())
	p.cam.rotation.x = p.pitch

func _run(w) -> void:
	var p = w.local_player
	p.inv[0] = {"id": "spyglass", "n": 1}
	p.sel = 0
	p._on_slot_changed()
	for c in w.creatures.values():
		c.attack_cd = 999.0
	var chart_all := "--all" in OS.get_cmdline_user_args()
	var fails := 0
	for wi in w.wrecks.size():
		var wp: Vector3 = w.wrecks[wi]["node"].global_position
		var wisl = null
		var wd := 1e9
		for i2 in w.islands:
			var dd: float = Vector2(i2.position.x - wp.x, i2.position.z - wp.z).length()
			if dd < wd: wd = dd; wisl = i2
		var outw: Vector3 = Vector3(wp.x - wisl.position.x, 0.0, wp.z - wisl.position.z).normalized()
		var fp: Vector3 = wp + outw * 210.0
		p.discovered.clear()
		if chart_all:
			for isl in w.islands: p.discovered[str(isl.idx)] = true
		p.global_position = Vector3(fp.x, Waves.height(fp.x, fp.z, get_root().get_node("Game").now()) - 1.25, fp.z)
		p.velocity = Vector3.ZERO
		await physics_frame
		p.m19s_force = true
		var t0 := Time.get_ticks_msec()
		var keys := {}
		var maxa := 0.0
		var t_ch := -1.0
		while Time.get_ticks_msec() - t0 < 5000:
			_aim(p, wp + Vector3(0, 1.0, 0))
			await process_frame
			keys[p.m19s_key] = true
			var f: Vector3 = -p.cam.global_transform.basis.z
			var a := rad_to_deg(f.angle_to(wp + Vector3(0, 1.0, 0) - p.cam.global_position))
			if p.m19s_key != "": maxa = maxf(maxa, a)
			if t_ch < 0.0 and p.discovered.has("w%d" % wi): t_ch = (Time.get_ticks_msec() - t0) / 1000.0
		p.m19s_force = false
		var ok: bool = t_ch >= 0.0 and t_ch < 2.3
		if not ok: fails += 1
		var ground: float = w.terrain_height(fp.x, fp.z)
		print("REVSPY w%d ok=%s charted_at=%.2f keys=%s max_off=%.2f deg wreck_y=%.1f island=%d R=%.0f wd=%.0f ground_at_player=%.1f under=%s cam_y=%.2f info=%s" % [
			wi, ok, t_ch, str(keys.keys()), maxa, wp.y, wisl.idx, wisl.radius, wd, ground, p.under, p.cam.global_position.y, p.m19s_info])
		print("REVSPY   charted: ", p.discovered.keys())
		for i in 30: await process_frame
	print("REVSPY done fails=%d of %d" % [fails, w.wrecks.size()])
	quit()
