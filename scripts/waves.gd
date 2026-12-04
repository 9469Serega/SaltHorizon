class_name Waves
## CPU copy of the ocean wave function. MUST match shaders/ocean.gdshader.

# dir_x, dir_z, amplitude, wavelength, speed
const W := [
	[1.0, 0.3, 0.32, 23.0, 3.2],
	[0.6, 1.0, 0.20, 13.0, 2.4],
	[-0.4, 0.9, 0.12, 7.5, 1.9],
	[0.9, -0.6, 0.06, 4.1, 1.3],
]
static var amp_scale := 1.0

static func height(x: float, z: float, t: float) -> float:
	var h := 0.0
	for w in W:
		var d := Vector2(w[0], w[1]).normalized()
		var k: float = TAU / w[3]
		h += w[2] * sin(k * (d.x * x + d.y * z) - k * w[4] * t)
	return h * amp_scale
