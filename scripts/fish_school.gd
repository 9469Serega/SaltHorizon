extends Node3D
## Cosmetic school of fish circling under water near an island (client-side only).
## --- M19 reef: the school scatters smoothly away from a swimmer who comes close and closes up again once they
## have gone (each fish is pushed out along its own line from the swimmer, darting faster while it flees).

var fish := []
var center := Vector3.ZERO
var radius := 6.0
var scare := 0.0          # --- M19 reef: 0 calm .. 1 fleeing (tests)

func _ready() -> void:
	var mesh := Game.model_mesh("fish")
	for i in 14:
		var mi := MeshInstance3D.new()
		mi.mesh = mesh
		Game.apply_swim(mi, "fish")
		mi.set_instance_shader_parameter("phase", randf() * 10.0)
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(mi)
		fish.append({"n": mi, "a": randf() * TAU, "r": radius * randf_range(0.6, 1.2), "y": randf_range(-3.5, -1.6), "s": randf_range(0.5, 0.8), "ph": randf() * 10.0,
			"off": Vector3.ZERO})

func _process(dt: float) -> void:
	var cam := get_viewport().get_camera_3d()
	if cam == null or cam.global_position.distance_to(center) > 90.0:
		visible = false
		return
	visible = true
	var cp := cam.global_position
	var sc := 0.0
	for f in fish:
		var base := center + Vector3(cos(f["a"]) * f["r"], f["y"] + sin(f["a"] * 3.0) * 0.3, sin(f["a"]) * f["r"])
		# --- M19 reef: flee from the swimmer
		var off: Vector3 = f["off"]
		var d := base + off - cp
		var dist := d.length()
		var push := 1.0 - smoothstep(2.5, 6.5, dist)
		var want := Vector3.ZERO
		if push > 0.0:
			var aw := d / maxf(dist, 0.01)
			want = aw * 4.5 * push
		off = off.lerp(want, clampf(dt * (2.5 if push > 0.0 else 0.5), 0.0, 1.0))
		f["off"] = off
		sc = maxf(sc, push)
		f["a"] += dt * f["s"] * (1.0 + push * 1.5)
		f["ph"] += dt * 9.0 * (1.0 + push)
		var p := base + off
		p.y = minf(p.y, -0.5)
		var n: MeshInstance3D = f["n"]
		n.global_position = p
		n.rotation.y = -f["a"] + sin(f["ph"]) * 0.04
		n.set_instance_shader_parameter("swim", 1.0 + push * 1.2)
	scare = sc
