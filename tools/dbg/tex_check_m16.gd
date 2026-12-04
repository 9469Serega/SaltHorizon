extends SceneTree
## M16 check: every remodeled model loads, has exactly one mesh, and every surface has a loadable albedo
## texture (normal/ORM textures, when present, must load too).
##   godot --headless --path . --script tools/dbg/tex_check_m16.gd
const MODELS := [
	# 70_raft_props
	"foundation", "wreck", "lighthouse", "sea_cave", "camp_tent", "clay_deposit", "bush_berry",
	# 80_debris_materials
	"plank", "leaves", "bottle", "scrap", "stick", "rope_coil", "vine", "cloth_fold", "nails", "hide",
	"turtle_shell", "stone_item", "clay_item", "ore", "obsidian", "ingot", "coconut",
	# 90_hand_items
	"fp_arm", "bow", "arrow", "rod", "map", "note_scroll", "bandage", "flippers", "air_tank", "dive_lamp",
	"cup", "cup_fresh", "cup_salt",
	# 95_food
	"meat_raw", "meat_cooked", "fish_cooked", "shark_raw", "shark_cooked", "jerky", "soup_bowl", "berries",
	"herbs", "seeds",
	# touched by the rebuild (base / 60_tools)
	"axe", "hammer",
]

func _tex_ok(t: Texture2D) -> bool:
	if t == null: return false
	var img := t.get_image()
	return img != null and img.get_width() > 0

func _init():
	var bad := 0; var total := 0; var failed := 0; var models := 0; var glass := 0
	for m in MODELS:
		var ps: PackedScene = load("res://assets/models/%s.glb" % m)
		if ps == null:
			print("FAIL ", m, " does not load"); failed += 1; continue
		models += 1
		var n: Node = ps.instantiate()
		var mis := n.find_children("*", "MeshInstance3D", true, false)
		if mis.size() != 1: print("WARN ", m, " mesh instances=", mis.size())
		var line := "%-14s" % m
		for mi in mis:
			var mesh: Mesh = mi.mesh
			var tris := 0
			for s in mesh.get_surface_count():
				var arr := mesh.surface_get_arrays(s)
				var idx: PackedInt32Array = arr[Mesh.ARRAY_INDEX]
				tris += idx.size() / 3 if idx.size() > 0 else (arr[Mesh.ARRAY_VERTEX] as PackedVector3Array).size() / 3
				var mat = mesh.surface_get_material(s)
				total += 1
				if not (mat is BaseMaterial3D):
					print("  ", m, " surf", s, " material is not BaseMaterial3D: ", mat); bad += 1; continue
				var b := mat as BaseMaterial3D
				var ok := _tex_ok(b.albedo_texture)
				if not ok and b.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED and b.albedo_color.a < 0.99:
					# flat tinted glass (alpha < 1, no texture) is intentional, e.g. the lighthouse lantern glazing
					glass += 1
					print("  GLASS (untextured, alpha %.2f) " % b.albedo_color.a, m, " surf", s, " mat=", b.resource_name)
				elif not ok:
					bad += 1
					print("  MISSING ", m, " surf", s, " mat=", b.resource_name, " albedo=", b.albedo_texture)
				if b.normal_enabled and not _tex_ok(b.normal_texture):
					bad += 1; print("  MISSING normal ", m, " surf", s, " mat=", b.resource_name)
				if b.roughness_texture and not _tex_ok(b.roughness_texture):
					bad += 1; print("  MISSING rough ", m, " surf", s, " mat=", b.resource_name)
				line += "  [%s alb=%s%s%s%s]" % [b.resource_name, (b.albedo_texture.resource_path.get_file() if b.albedo_texture else "NONE"),
					" nrm" if b.normal_enabled else "", " orm" if b.roughness_texture else "",
					(" T%d/cull%d" % [b.transparency, b.cull_mode]) if (b.transparency != 0 or b.cull_mode != 0) else ""]
			line += "  tris=%d aabb=%s" % [tris, mesh.get_aabb()]
		print(line)
		n.free()
	print("TEXCHECK16 models=", models, "/", MODELS.size(), " load_failed=", failed, " surfaces=", total, " missing=", bad, " untextured_glass=", glass)
	quit()
