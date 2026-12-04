extends SceneTree
## M19 reef: placement check as in the autotest, with the reason for every bad piece.
##   godot --headless --path . -s tools/dbg/m19_reef_place.gd -- --single --seed=N
var main: Node
var t := 0.0
var started := false

func _initialize() -> void:
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _process(dt: float) -> bool:
	t += dt
	var w = main.get("world")
	if started: return false
	if w == null or w.local_player == null or t < 3.0: return false
	started = true
	_run(w)
	return false

func _run(w) -> void:
	var bad := 0
	var total := 0
	var why := {}
	for isl in w.islands:
		var d: Dictionary = isl.m19_generate()
		for model in d["xf"]:
			var ab: AABB = Island.m19_aabb(model)
			var foot := maxf(maxf(-ab.position.x, ab.end.x), maxf(-ab.position.z, ab.end.z))
			for xf in d["xf"][model]:
				total += 1
				var o: Vector3 = (xf as Transform3D).origin
				var s: float = (xf as Transform3D).basis.get_scale().x
				var r := []
				if o.y + ab.end.y * s >= -0.7: r.append("top %.2f" % (o.y + ab.end.y * s))
				if o.y > isl.m19_ground(o.x, o.z).x + 0.001: r.append("centre %.3f" % (o.y - isl.m19_ground(o.x, o.z).x))
				for dd in [Vector2(1, 0), Vector2(-1, 0), Vector2(0, 1), Vector2(0, -1)]:
					var g: float = isl.m19_ground(o.x + dd.x * foot * s * 0.8, o.z + dd.y * foot * s * 0.8).x
					if o.y > g + 0.05: r.append("foot %.3f" % (o.y - g))
				var vx: float = roundf(o.x / Island.STEP) * Island.STEP
				var vz: float = roundf(o.z / Island.STEP) * Island.STEP
				var dh: float = absf(isl.m19_ground(vx, vz).x - isl.height_local(vx, vz))
				if dh > 0.01: r.append("mesh %.2f" % dh)
				if not r.is_empty():
					bad += 1
					var k: String = model + " " + str(r[0]).split(" ")[0]
					why[k] = int(why.get(k, 0)) + 1
					if bad < 12: print("M19PLACE bad isl %d %s o %s s %.2f %s" % [isl.idx, model, o, s, str(r)])
	print("M19PLACE seed %d bad %d of %d %s" % [0, bad, total, str(why)])
	quit()
