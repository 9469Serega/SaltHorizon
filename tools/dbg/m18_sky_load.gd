extends SceneTree
## M18 sky: load scripts one by one (finds a script that crashes the GDScript compiler).
func _initialize() -> void:
	for p in OS.get_cmdline_user_args():
		print("LOAD ", p)
		var s = load(p)
		print("  -> ", s != null)
	quit()
