extends OmniLight3D
var _t := randf() * 10.0
var base := 2.2
func _process(dt: float) -> void:
	_t += dt
	light_energy = base * (0.85 + 0.15 * sin(_t * 13.0) * sin(_t * 7.3 + 1.0))
