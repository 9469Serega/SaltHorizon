extends SceneTree
func _conv(v):
	if v is Dictionary:
		var d := {}
		for k in v: d[str(k)] = _conv(v[k])
		return d
	if v is Array:
		var a := []
		for x in v: a.append(_conv(x))
		return a
	if v is Color: return "#" + v.to_html(false)
	if v is Vector3: return [v.x, v.y, v.z]
	return v
func _init():
	var s: GDScript = load("res://scripts/items.gd")
	var m := s.get_script_constant_map()
	var out := {}
	for k in m: out[k] = _conv(m[k])
	var f := FileAccess.open("res://items.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(out, "  "))
	quit()
