extends SceneTree
## M18 sky review renders: noon, sunset (towards / away from the sun), blue hour, night with the moon (sky and the
## moon path on the sea), morning mist (sea, beach, from above), a rainbow after rain and a storm with a lightning
## bolt; prints the frame time of a few of them. Boots the real main scene (single player) and also runs on the v17
## copy (features it lacks are skipped), so before/after shots come from the same spots and times:
##   xvfb-run -a -s "-screen 0 1280x720x24" godot --path . --resolution 1280x720 -s tools/dbg/m18_sky.gd -- --single --seed=1337 --out=DIR [--only=a,b]
##   ... godot --path /tmp/claude-0/v17pkg --resolution 1280x720 -s /home/user/salt_horizon/tools/dbg/m18_sky.gd -- --single --seed=1337 --out=DIR
const SKY := "/home/user/salt_horizon/scripts/sky_fx.gd"
var main: Node
var out := "/tmp/m18_sky"
var only := []
var t := 0.0
var started := false
var hold := -1.0         # world time held while a shot settles
var pose := {}           # pos, yaw, pitch forced on the local player every frame
var sky: Script
var game: Node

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
	if started and w != null and w.local_player != null and pose.has("pos"):
		var p = w.local_player
		p.global_position = pose["pos"]; p.velocity = Vector3.ZERO
		p.rotation.y = pose["yaw"]; p.pitch = pose["pitch"]; p.cam.rotation.x = pose["pitch"]
	if started: return false
	var hud = main.get("hud")
	if w == null or w.local_player == null or hud == null or t < 6.0: return false
	started = true
	_run(w)
	return false

func _want(name: String) -> bool:
	return only.is_empty() or name in only

func _shot(name: String) -> void:
	get_root().get_texture().get_image().save_png("%s/%s.png" % [out, name])
	print("M18SKY shot ", name)

func _frames(n: int) -> void:
	for i in n: await process_frame

## Average frame time over n frames (software rendering: mostly the GPU side).
func _measure(name: String, n: int) -> void:
	await process_frame
	var t0 := Time.get_ticks_usec()
	for i in n: await process_frame
	print("M18SKY frame %s %.1f ms" % [name, float(Time.get_ticks_usec() - t0) / 1000.0 / n])

static func _wt(day: int, phase: float) -> float:
	return (float(day) + phase - 0.3) * 1200.0

## Day phase at which the sun stands deg degrees high (morning or evening) on the M18 sun path.
func _phase_for(deg: float, evening: bool) -> float:
	var y := sin(deg_to_rad(deg)) / cos(sky.LAT)
	var h := asin(clampf(y, -1.0, 1.0))
	if evening: h = PI - h
	return fposmod(0.25 + h / TAU, 1.0)

static func _yaw_to(dir: Vector3) -> float:
	return atan2(-dir.x, -dir.z)

func _sun_pos(w) -> Vector3:
	return (w.sun.global_transform.basis.z as Vector3).normalized()

## Hold the time, stand at spot, look along yaw/pitch, let it settle and save.
func _take(w, name: String, wt: float, spot: Vector3, yaw: float, pitch: float, settle := 40, measure := false) -> void:
	hold = wt
	pose = {"pos": spot, "yaw": yaw, "pitch": pitch}
	await _frames(settle)
	if measure: await _measure(name, 12)
	_shot(name)

func _run(w) -> void:
	var p = w.local_player
	w.storm_override = 0.0
	for c in w.creatures.values():
		if c.kind in ["shark", "hammerhead", "crocodile"]: c.set("attack_cd", 999.0)
	var raft: Node3D = w.structures.values()[0]
	var on_raft: Vector3 = raft.to_global(Vector3(1, 1.0, 1))
	var isl = null
	for i in w.islands:
		if not i.beach_points.is_empty() and i.biome in ["beach", "jungle"]: isl = i; break
	if isl == null: isl = w.islands[0]
	var to_isl: Vector3 = isl.position - on_raft; to_isl.y = 0.0; to_isl = to_isl.normalized()
	var bp: Vector3 = isl.position + isl.beach_points[0]
	var inland: Vector3 = isl.position - bp; inland.y = 0.0; inland = inland.normalized()
	var beach: Vector3 = bp - inland * 1.0 + Vector3(0, 0.3, 0)
	print("M18SKY island %s raft %s beach %s" % [isl.biome, str(on_raft), str(beach)])
	var noon := _wt(2, 0.5)
	if _want("noon_sea"): await _take(w, "noon_sea", noon, on_raft, _yaw_to(to_isl), 0.02, 40, true)
	if _want("noon_sky"): await _take(w, "noon_sky", noon, on_raft, _yaw_to(to_isl) + 1.6, 0.5)
	if _want("noon_beach"): await _take(w, "noon_beach", noon, beach, _yaw_to(inland) + 0.9, -0.05)
	# sunset: the sun 4 deg high, then the blue hour with the sun 5 deg below the horizon
	var ss := _wt(2, _phase_for(4.0, true))
	if _want("sunset_sun") or _want("sunset_away"):
		hold = ss; await _frames(3)
		var sp := _sun_pos(w)
		if _want("sunset_sun"): await _take(w, "sunset_sun", ss, on_raft, _yaw_to(Vector3(sp.x, 0, sp.z)), 0.1, 40, true)
		if _want("sunset_away"): await _take(w, "sunset_away", ss, on_raft, _yaw_to(Vector3(-sp.x, 0, -sp.z)), 0.12)
	if _want("sunset_beach"):
		hold = ss; await _frames(3)
		var sp2 := _sun_pos(w)
		await _take(w, "sunset_beach", ss, beach, _yaw_to(Vector3(sp2.x, 0, sp2.z)) + 0.5, 0.05)
	var bh := _wt(2, _phase_for(-5.0, true))
	if _want("bluehour"):
		hold = bh; await _frames(3)
		var sp3 := _sun_pos(w)
		var sd3: Vector3 = sky.sun_dir(bh)
		if sp3.y > 0.0: sp3 = sd3   # v17 lit the night from below: aim at the M18 sun instead
		await _take(w, "bluehour", bh, on_raft, _yaw_to(Vector3(sp3.x, 0, sp3.z)) + 0.4, 0.15)
	# night: the first nights have a waxing gibbous moon; look at it, then at its path on the sea
	var nm := _wt(1, 0.02)
	var md: Vector3 = sky.moon_dir(nm)
	print("M18SKY moon age %.3f lit %.2f elev %.1f" % [sky.moon_age(nm), sky.moon_lit(nm), rad_to_deg(asin(md.y))])
	if _want("night_moon"): await _take(w, "night_moon", nm, on_raft, _yaw_to(Vector3(md.x, 0, md.z)), asin(md.y) - 0.2, 40, true)
	if _want("night_stars"):
		var fx = w.get("m18_sky")
		var sy := _yaw_to(Vector3(md.x, 0, md.z)) + 2.4
		if fx: fx.meteor_debug = Vector3(-sin(sy + 0.25), 0.75, -cos(sy + 0.25))   # a shooting star in view
		await _take(w, "night_stars", nm, on_raft, sy, 0.6)
		if fx: fx.meteor_debug = Vector3.ZERO
	var ns := _wt(1, 0.0)
	for k in 60:   # the moon ~15 deg high, late in the night
		var md2: Vector3 = sky.moon_dir(ns)
		if md2.y < sin(deg_to_rad(16.0)): break
		ns += 10.0
	var md3: Vector3 = sky.moon_dir(ns)
	if _want("night_sea"): await _take(w, "night_sea", ns, on_raft, _yaw_to(Vector3(md3.x, 0, md3.z)), 0.02)
	if _want("night_beach"): await _take(w, "night_beach", ns, beach, _yaw_to(inland) + 0.9, -0.05)
	# a new-moon night: only the stars and the Milky Way (look up along the band), and the beach in starlight
	var nd := _wt(6, 0.0)
	var sb: Basis = sky.star_basis(nd)
	var mw_n := Vector3(0.3, 0.55, 0.78).normalized()
	var u1 := mw_n.cross(Vector3(0, 0, 1)).normalized()
	var u2 := mw_n.cross(u1)
	var best := Vector3.UP
	for k in 72:
		var a := TAU * k / 72.0
		var dd: Vector3 = sb.inverse() * (u1 * cos(a) + u2 * sin(a))
		if dd.y > 0.35 and dd.y < 0.6: best = dd; break
	print("M18SKY new moon lit %.2f, milky way at elev %.1f" % [sky.moon_lit(nd), rad_to_deg(asin(best.y))])
	if _want("night_dark"): await _take(w, "night_dark", nd, on_raft, _yaw_to(Vector3(best.x, 0, best.z)), asin(best.y) - 0.1, 40, true)
	if _want("night_dark_beach"): await _take(w, "night_dark_beach", nd, beach, _yaw_to(inland) + 0.9, -0.05)
	# dawn (the sun 6 deg below the horizon) and the golden hour (12 deg up, light from the side)
	var dw := _wt(2, _phase_for(-6.0, false))
	if _want("dawn"):
		hold = dw; await _frames(3)
		var sd5: Vector3 = sky.sun_dir(dw)
		await _take(w, "dawn", dw, on_raft, _yaw_to(Vector3(sd5.x, 0, sd5.z)) - 0.5, 0.1)
	var gh := _wt(2, _phase_for(12.0, true))
	if _want("golden"):
		hold = gh; await _frames(3)
		var sp6 := _sun_pos(w)
		await _take(w, "golden", gh, beach, _yaw_to(Vector3(sp6.x, 0, sp6.z)) + 1.9, -0.02)
	# morning mist: just after sunrise, from the raft, the beach and from above the island
	var mm := _wt(2, _phase_for(3.0, false))
	if _want("mist_sea"): await _take(w, "mist_sea", mm, on_raft, _yaw_to(to_isl), 0.03, 40, true)
	if _want("mist_beach"): await _take(w, "mist_beach", mm, beach, _yaw_to(inland) + 0.6, 0.0)
	if _want("mist_high"):
		hold = mm
		var cam := Camera3D.new(); cam.fov = 70.0; cam.far = 3000.0
		w.add_child(cam)
		cam.global_position = bp - inland * 60.0 + Vector3(0, 28, 0)
		cam.look_at(isl.position + Vector3(0, 2, 0))
		cam.current = true
		await _frames(40)
		_shot("mist_high")
		cam.current = false; p.cam.current = true; cam.queue_free()
	var m9 := _wt(2, 0.375)
	if _want("mist_9am"): await _take(w, "mist_9am", m9, on_raft, _yaw_to(to_isl), 0.03)
	# rainbow: late afternoon after a shower, the sun ~20 deg high, looking away from it
	var rb := _wt(2, _phase_for(20.0, true))
	if _want("rainbow"):
		hold = rb; await _frames(3)
		if "m18_rainbow_force" in w: w.m18_rainbow_force = 1.0
		w.storm_override = 0.12
		var sp4 := _sun_pos(w)
		await _take(w, "rainbow", rb, on_raft, _yaw_to(Vector3(-sp4.x, 0, -sp4.z)), 0.22, 50)
		if "m18_rainbow_force" in w: w.m18_rainbow_force = -1.0
		w.storm_override = 0.0
	# storm with a lightning bolt over the sea
	if _want("storm_bolt") or _want("storm_night_calm"):
		var st := _wt(2, 0.6)
		w.storm_override = 1.0
		var yaw := _yaw_to(to_isl) + 2.2
		await _take(w, "storm_calm", st, on_raft, yaw, 0.12, 40)
		if w.has_method("m18_debug_bolt"): w.m18_debug_bolt(Vector3(-sin(yaw), 0, -cos(yaw)), 900.0)
		await _frames(3)
		_shot("storm_bolt")
		if w.has_method("m18_debug_bolt"): w.m18_debug_bolt(Vector3.ZERO, 0.0)
		await _take(w, "storm_night_calm", _wt(3, 0.02), on_raft, yaw, 0.12, 40)   # the same at night
		if w.has_method("m18_debug_bolt"):
			w.m18_debug_bolt(Vector3(-sin(yaw + 0.3), 0, -cos(yaw + 0.3)), 1300.0)
			await _frames(3)
			_shot("storm_night_bolt")
			w.m18_debug_bolt(Vector3.ZERO, 0.0)
		w.storm_override = 0.0
	print("M18SKY done")
	quit()
