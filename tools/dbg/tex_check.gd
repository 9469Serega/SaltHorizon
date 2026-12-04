extends SceneTree
func _init():
	var bad := 0; var total := 0
	for m in ["boar", "anchor", "palm0", "wall", "turtle", "axe"]:
		var ps: PackedScene = load("res://assets/models/%s.glb" % m)
		var n: Node = ps.instantiate()
		for mi in n.find_children("*", "MeshInstance3D", true, false):
			var mesh: Mesh = mi.mesh
			for s in mesh.get_surface_count():
				var mat = mesh.surface_get_material(s)
				total += 1
				if mat is BaseMaterial3D:
					var t: Texture2D = mat.albedo_texture
					print(m, " surf", s, " albedo=", t.resource_path if t else "NONE", " normal=", mat.normal_texture.resource_path if mat.normal_texture else "-", " fmt=", t.get_image().get_format() if t else -1)
					if t == null: bad += 1
		n.free()
	print("TEXCHECK total=", total, " missing=", bad)
	quit()
