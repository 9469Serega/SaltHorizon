shader_type spatial;
// Wind sway for island vegetation (palms, grass, ferns, bushes, saplings, mangroves).
// Reproduces the Blender StandardMaterial3D look (albedo, normal map, roughness, alpha scissor)
// and adds vertex motion driven by global wind uniforms (registered at runtime by Island).
// Variants are built at runtime by inserting these defines after the first line:
//   FOL_DOUBLE  - double-sided leaves (cull_disabled)
//   FOL_SCISSOR - alpha-tested leaf cards
#ifdef FOL_DOUBLE
render_mode blend_mix, depth_draw_opaque, cull_disabled, diffuse_burley, specular_schlick_ggx;
#else
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;
#endif

global uniform float wind_strength;   // 1.0 normal breeze .. 1.7 full storm (World.wind_strength())
global uniform vec2 wind_dir;         // world XZ direction the wind blows to
global uniform float wind_time;       // animation clock, runs faster in storms
global uniform vec2 wind_scroll;      // gust field offset (in gust-tile units, wraps at 1)

// ---- surface (copied from the source StandardMaterial3D)
uniform vec4 albedo : source_color = vec4(1.0);
uniform sampler2D texture_albedo : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D texture_normal : hint_normal, filter_linear_mipmap, repeat_enable;
uniform float normal_scale = 1.0;
uniform float roughness = 0.8;
uniform float metallic = 0.0;
uniform float specular = 0.5;
uniform vec2 uv1_scale = vec2(1.0);
uniform vec2 uv1_offset = vec2(0.0);
uniform float alpha_scissor = 0.5;

// ---- sway profile (model space units)
uniform sampler2D gust_noise : filter_linear, repeat_enable;
uniform float gust_scale = 0.0143;    // 1 / gust tile size in metres
uniform float model_height = 1.0;     // bend weight = (y / model_height) ^ bend_pow, base stays fixed
uniform float bend_amp = 0.1;         // crown displacement at normal wind
uniform float bend_pow = 2.0;
uniform float bend_freq = 1.0;
uniform float flutter_amp = 0.0;      // leaves only
uniform float flutter_freq = 2.0;
uniform vec3 flutter_pivot = vec3(0.0); // flutter grows with distance from here (crown / plant base)
uniform float flutter_len = 1.0;

void vertex() {
	UV = UV * uv1_scale + uv1_offset;
	vec3 org = MODEL_MATRIX[3].xyz;
	// per-plant phase from its world position so neighbours never move in lockstep
	vec2 hp = fract(org.xz * vec2(0.1031, 0.1030));
	hp += dot(hp, hp.yx + 33.33);
	float ph = fract((hp.x + hp.y) * hp.x) * 6.2832;
	float gale = clamp((wind_strength - 1.0) / 0.7, 0.0, 1.5);
	// travelling gusts: low-frequency noise scrolled along the wind over world XZ
	float g = textureLod(gust_noise, org.xz * gust_scale - wind_scroll, 0.0).r;
	g = smoothstep(0.2, 0.8, g);
	float wt = wind_time;
	// wind axes in model space (instances are only yawed and uniformly scaled)
	vec3 ax = (vec4(wind_dir.x, 0.0, wind_dir.y, 0.0) * MODEL_MATRIX).xyz;
	ax = ax / max(length(ax), 1e-5);
	vec3 side = vec3(-ax.z, 0.0, ax.x);
	// 1) whole-plant bend: base fixed, the crown moves most
	float bw = pow(clamp(VERTEX.y / model_height, 0.0, 1.0), bend_pow);
	float push = (0.2 + 0.8 * g) * (1.0 + gale * 3.2);
	float osc = sin(wt * bend_freq + ph) * 0.65 + sin(wt * bend_freq * 2.3 + ph * 1.7) * 0.25;
	osc *= (0.5 + 0.7 * g) * (1.0 + gale * 1.5);
	float crs = sin(wt * bend_freq * 0.77 + ph * 2.1) * 0.3 * (1.0 + gale);
	vec3 off = (ax * (push + osc) + side * crs) * (bend_amp * bw);
	// bend rather than shear: drop the vertex so stems and trunks keep their length
	float yv = max(VERTEX.y, model_height * 0.1);
	off.y -= min(dot(off.xz, off.xz) * 0.5 / yv, yv * 0.5);
	// 2) leaf flutter: small, faster, phase varies along the leaf
	if (flutter_amp > 0.0) {
		float fd = clamp(length(VERTEX - flutter_pivot) / flutter_len, 0.0, 1.0);
		float vp = dot(VERTEX, vec3(1.7, 1.3, 1.1)) + ph;
		float fs = wt * flutter_freq;
		vec3 f = vec3(sin(fs + vp) * 0.6, sin(fs * 1.37 + vp * 1.21), sin(fs * 0.83 + vp * 0.79 + 1.3) * 0.6);
		off += f * (flutter_amp * fd * fd * (0.35 + 0.9 * g) * (1.0 + gale * 2.0));
	}
	VERTEX += off;
}

void fragment() {
	vec4 tex = texture(texture_albedo, UV);
	ALBEDO = albedo.rgb * tex.rgb;
#ifndef FOL_DOUBLE
	// woody parts (trunks, crowns, stems): a touch warmer and richer, so shaded bark reads dark brown
	// under the blue sky light instead of cold grey-black
	float bl = dot(ALBEDO, vec3(0.3, 0.59, 0.11));
	ALBEDO = max(mix(vec3(bl), ALBEDO, 1.3) * vec3(1.1, 1.0, 0.86), vec3(0.0));
#endif
	METALLIC = metallic;
	ROUGHNESS = roughness;
	SPECULAR = specular;
	NORMAL_MAP = texture(texture_normal, UV).rgb;
	NORMAL_MAP_DEPTH = normal_scale;
#ifdef FOL_DOUBLE
	// thin leaves and blades let sunlight through: backlit fronds glow green instead of going black
	BACKLIGHT = ALBEDO * 0.55;
#endif
#ifdef FOL_SCISSOR
	ALPHA = albedo.a * tex.a;
	ALPHA_SCISSOR_THRESHOLD = alpha_scissor;
#endif
}
