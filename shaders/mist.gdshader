shader_type spatial;
// --- M18 sky: morning mist. One full-screen pass computing exponential height fog along each view ray (dense at sea
// level, thinning with height), so the sea, the beaches and island valleys sink into soft mist while hills stand out;
// the mist is lit warm towards the low sun. The ray ends at the scene depth or at the sea surface.
render_mode unshaded, blend_mix, depth_draw_never, depth_test_disabled, cull_disabled, fog_disabled, shadows_disabled;

uniform sampler2D depth_tex : hint_depth_texture, filter_nearest;
uniform sampler2D mist_noise : repeat_enable, filter_linear_mipmap;
uniform float amount = 0.0;          // 0..1
uniform float density = 0.013;       // extinction per metre at sea level
uniform float falloff = 0.4;         // 1/m: the mist thins with height (a low layer: island tops stand out)
uniform float sea_y = 0.0;
uniform vec3 mist_color : source_color = vec3(0.85, 0.86, 0.88);
uniform vec3 sun_color : source_color = vec3(1.0, 0.8, 0.6);
uniform vec3 sun_dir = vec3(0.0, 1.0, 0.0);
uniform vec2 drift = vec2(0.0);
uniform float max_dist = 2200.0;

void vertex() {
	POSITION = vec4(VERTEX.xy, 1.0, 1.0);   // the 2x2 quad covers the screen
}

void fragment() {
	float depth = texture(depth_tex, SCREEN_UV).r;
	vec4 v = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, depth, 1.0);
	v.xyz /= v.w;
	float dist = depth <= 0.000001 ? max_dist : min(length(v.xyz), max_dist);
	vec3 ro = INV_VIEW_MATRIX[3].xyz;
	vec3 rd = normalize((INV_VIEW_MATRIX * vec4(v.xyz, 0.0)).xyz);
	// the sea surface hides what lies below it
	if (rd.y < -0.0001 && ro.y > sea_y) dist = min(dist, (sea_y - ro.y) / rd.y);
	// integral of density * exp(-falloff * height) along the ray
	float a = density * exp(-falloff * max(ro.y - sea_y, 0.0));
	float dy = rd.y * dist * falloff;
	float od = abs(dy) > 0.001 ? a * dist * (1.0 - exp(-dy)) / dy : a * dist;
	// patchy banks drifting with the air
	vec3 mid = ro + rd * min(dist, 400.0) * 0.5;
	float n = texture(mist_noise, mid.xz * 0.0035 + drift).r;
	od *= 0.45 + 1.1 * n;
	float alpha = (1.0 - exp(-od)) * amount;
	float fwd = pow(max(dot(rd, sun_dir), 0.0), 5.0);
	ALBEDO = mist_color + sun_color * fwd * 0.55;
	ALPHA = clamp(alpha, 0.0, 0.9);
}
