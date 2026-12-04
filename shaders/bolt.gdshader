shader_type spatial;
// --- M18 sky: a lightning bolt (scripts/sky_fx.gd builds the branching strips). A hot core with a soft glow,
// additive and above the HDR glow threshold so it blooms; it fades into the cloud base at the top.
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled, shadows_disabled;

uniform float intensity = 0.0;
uniform vec3 tint : source_color = vec3(0.82, 0.87, 1.0);

void fragment() {
	float x = UV.x * 2.0 - 1.0;
	float core = exp(-x * x * 30.0);
	float halo = exp(-x * x * 3.0);
	float top = smoothstep(1.0, 0.86, UV.y);
	ALBEDO = tint * (core * 9.0 + halo * 0.6) * COLOR.a * intensity * top;
	ALPHA = 1.0;
}
