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
# --- M23 tides: gentle semi-diurnal ocean tide (matches ocean.gdshader tide_y uniform)
const TIDE_PERIOD := 450.0
const TIDE_AMP := 0.14
static var tide_scale := 1.0

static func m23_tide(t: float) -> float:
	return sin(t * TAU / TIDE_PERIOD) * TIDE_AMP * tide_scale

static func m23_tide_label(t: float) -> String:
	var s := sin(t * TAU / TIDE_PERIOD)
	var c := cos(t * TAU / TIDE_PERIOD)
	if s > 0.65: return "Полная вода"
	if s < -0.65: return "Малая вода"
	return "Прилив" if c >= 0.0 else "Отлив"

static func height(x: float, z: float, t: float) -> float:
	var h := 0.0
	for w in W:
		var d := Vector2(w[0], w[1]).normalized()
		var k: float = TAU / w[3]
		h += w[2] * sin(k * (d.x * x + d.y * z) - k * w[4] * t)
	return h * amp_scale + m23_tide(t)
