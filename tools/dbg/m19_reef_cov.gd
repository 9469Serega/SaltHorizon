extends SceneTree
## M19 reef: coverage of the shelf by coral clusters and meadows (ASCII map of one island).
##   godot --headless --path . -s tools/dbg/m19_reef_cov.gd -- --single --seed=1337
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

var tris := {}
func _tris(m: String) -> int:
	if tris.has(m): return tris[m]
	var n := 0
	for p in Island.m19_parts(m):
		var mesh: Mesh = p[0]
		for s in mesh.get_surface_count():
			var a := mesh.surface_get_arrays(s)
			var idx = a[Mesh.ARRAY_INDEX]
			n += (idx.size() if idx != null else (a[Mesh.ARRAY_VERTEX] as PackedVector3Array).size()) / 3
	tris[m] = n
	return n

## triangles drawn (quality 1, view distance 1) from a camera at p, chunk ranges approximated per instance
func _budget(w, p: Vector3) -> Array:
	var t := 0
	var inst := 0
	for isl in w.islands:
		if Vector2(isl.position.x - p.x, isl.position.z - p.z).length() > isl.extent() + 140.0: continue
		var d: Dictionary = isl.m19_generate()
		for m in d["xf"]:
			var vis: float = float(Island.M19_VIS.get(m, Island.M19_VIS_DEFAULT))
			var tm := _tris(m)
			for xf in d["xf"][m]:
				if ((xf as Transform3D).origin + isl.position).distance_to(p) < vis:
					t += tm; inst += 1
	return [t, inst]

func _run(w) -> void:
	for isl in [w.islands[3], w.islands[22], w.islands[0]]:
		for a in [0.6, 2.2, 4.0]:
			var dir := Vector3(cos(a), 0, sin(a))
			var r: float = isl.radius * 0.6
			var best := Vector3.ZERO
			while r < isl.extent():
				var q: Vector3 = isl.position + dir * r
				var h: float = isl.height_world(q.x, q.z)
				if h <= -6.0: best = Vector3(q.x, h + 2.0, q.z); break
				r += 0.5
			var b := _budget(w, best)
			var shore: Vector3 = isl.position + dir * isl.radius * 0.8 + Vector3(0, 2.0, 0)
			var b2 := _budget(w, shore)
			print("M19TRI isl %d a %.1f reef cam %.2fM tris %d inst | shore %.2fM tris %d inst" % [isl.idx, a, b[0] / 1e6, b[1], b2[0] / 1e6, b2[1]])
	var tot_in := 0
	var tot := 0
	for isl in w.islands:
		var d: Dictionary = isl.m19_generate()
		var cl: Array = d["clusters"]
		var me: Array = d["meadows"]
		var e: float = isl.extent()
		var n_in := 0
		var n := 0
		var g_in := 0
		var g_n := 0
		var map := []
		var step := 2.0
		var z := -e
		while z < e:
			var row := ""
			var x := -e
			while x < e:
				var h: float = isl.m19_ground(x, z).x
				var wx: float = x + isl.position.x
				var wz: float = z + isl.position.z
				var ch := " "
				if h > 0.0: ch = "#"
				elif h > -1.8: ch = "."
				elif h > -12.0: ch = "-"
				elif h > -24.0: ch = "~"
				var inside := false
				for c in cl:
					if Vector2(c.x - wx, c.z - wz).length() < absf(c.w): inside = true; break
				var ing := false
				for c in me:
					if Vector2(c.x - wx, c.z - wz).length() < c.w: ing = true; break
				if h <= -2.0 and h > -12.0:
					n += 1
					if inside: n_in += 1
				if h <= -1.0 and h > -4.6:
					g_n += 1
					if ing: g_in += 1
				if inside: ch = "C"
				elif ing: ch = "g"
				row += ch
				x += step
			map.append(row)
			z += step
		tot += n; tot_in += n_in
		print("M19COV isl %d %s r=%.0f coral cover %.2f (%d/%d) grass cover %.2f clusters %d meadows %d" % [isl.idx, isl.biome, isl.radius, float(n_in) / maxf(n, 1), n_in, n, float(g_in) / maxf(g_n, 1), cl.size(), me.size()])
		if isl.idx == 3:
			for r in map: print("M19MAP ", r)
	print("M19COV total coral cover %.2f" % (float(tot_in) / maxf(tot, 1)))
	quit()
