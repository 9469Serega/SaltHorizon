extends SceneTree
## Fast M20 UI verification (runs _m20_ui_tests and _m19_ui_tests headless in ~10s).
var main: Node
var ran := false

func _initialize() -> void:
	main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
	get_root().add_child(main)

func _process(_dt: float) -> bool:
	if ran: return false
	var w = main.get("world")
	var h = main.get("hud")
	if w != null and h != null and h.player != null and w.ready_for_play:
		ran = true
		_run()
	return false

func _run() -> void:
	var p = main.world.local_player
	await main._m19_ui_tests()
	await main._m20_ui_tests(p)
	var hud = main.hud
	hud.m17_fit_build_menu(720.0)
	var h720: float = hud.build_panel.get_combined_minimum_size().y
	hud.m17_fit_build_menu(900.0)
	var h900: float = hud.build_panel.get_combined_minimum_size().y
	var grid: Control = hud._m17_build_scroll.get_child(0)
	var need: float = grid.get_combined_minimum_size().y
	var full: bool = hud._m17_build_scroll.custom_minimum_size.y >= need - 0.5
	main._check("m17 review fit check (%d / %d / need %d)" % [int(h720), int(h900), int(need)], h720 <= 705.0 and h900 <= 885.0 and (full or need > 750.0))
	quit()
