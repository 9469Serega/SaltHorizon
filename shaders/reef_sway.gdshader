shader_type spatial;
// --- M19 reef: under-water decoration (corals, sponges, anemones, seagrass, kelp, reef rocks, shells, urchins).
// Reproduces the model's StandardMaterial3D look (albedo texture, normal map, roughness, alpha scissor), sways
// soft growth in the swell and gives everything the terrain's under-water tint and moving caustics, so the
// decoration sits in the same light as the sea bed (scripts/island.gd builds the materials, one per model surface).
// Sway: height weighted (the base stays put), a surge that travels across the reef along a fixed direction (a
// meadow ripples as one), a faster flick and a sideways roll with a per-plant phase; kelp blades also twist.
// Variants are made at runtime by inserting these defines after the first line:
//   REEF_DOUBLE  - double-sided (cull_disabled)
//   REEF_SCISSOR - alpha-tested cards (fan nets)
#ifdef REEF_DOUBLE
render_mode blend_mix, depth_draw_opaque, cull_disabled, diffuse_burley, specular_schlick_ggx;
#else
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;
#endif

global uniform float m19_reef_time;    // World clock (Game.now()), the terrain's caustics run on the same clock
global uniform float m19_reef_surge;   // 1 calm .. ~2 in a storm (World)

uniform vec4 albedo : source_color = vec4(1.0);
uniform sampler2D texture_albedo : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D texture_normal : hint_normal, filter_linear_mipmap, repeat_enable;
uniform float normal_scale = 0.0;
uniform float roughness = 0.8;
uniform sampler2D texture_roughness : hint_roughness_g, filter_linear_mipmap, repeat_enable;
uniform vec4 roughness_channel = vec4(0.0);   // zero: no roughness map
uniform float specular = 0.4;
uniform vec2 uv1_scale = vec2(1.0);
uniform vec2 uv1_offset = vec2(0.0);
uniform float alpha_scissor = 0.5;
uniform float model_height = 1.0;   // model units
uniform float sway_amp = 0.0;       // displacement of the top in model units (0 = rigid)
uniform float sway_pow = 1.5;
uniform float sway_freq = 0.8;      // rad/s
uniform float twist = 0.0;          // rad at the top (kelp blades)
uniform float backlight = 0.0;      // light through thin leaves and tentacles
uniform float tint = 1.0;           // share of the terrain's depth tint

varying vec3 wpos;
varying vec3 wnrm;

const vec2 SURGE_DIR = vec2(0.8, 0.6);

void vertex() {
	UV = UV * uv1_scale + uv1_offset;
	if (sway_amp > 0.0) {
		vec3 org = MODEL_MATRIX[3].xyz;
		// per-plant phase from its world position so neighbours never move in lockstep
		vec2 hp = fract(org.xz * vec2(0.1031, 0.1030));
		hp += dot(hp, hp.yx + 33.33);
		float ph = fract((hp.x + hp.y) * hp.x) * 6.2832;
		float t = m19_reef_time;
		float k = clamp(VERTEX.y / model_height, 0.0, 1.0);
		float w = pow(k, sway_pow) * m19_reef_surge;
		// the swell pushes the water to and fro along SURGE_DIR; the push travels across the reef (~18 m waves)
		float surge = sin(t * sway_freq - dot(org.xz, SURGE_DIR) * 0.35 + ph * 0.3);
		float flick = sin(t * sway_freq * 2.3 + ph + k * 2.0);
		float roll = sin(t * sway_freq * 1.6 + ph * 2.0 + k * 3.0);
		// world directions into model space (instances are yawed, slightly tilted and uniformly scaled)
		vec3 ax = (vec4(SURGE_DIR.x, 0.0, SURGE_DIR.y, 0.0) * MODEL_MATRIX).xyz;
		ax /= max(length(ax), 1e-5);
		vec3 side = normalize(vec3(-ax.z, 0.0, ax.x));
		vec3 off = (ax * (surge * 0.8 + flick * 0.25) + side * roll * 0.35) * sway_amp * w;
		if (twist != 0.0) {
			float a = twist * k * sin(t * sway_freq * 0.9 + ph + k * 4.0);
			float c = cos(a), s = sin(a);
			VERTEX.xz = vec2(VERTEX.x * c - VERTEX.z * s, VERTEX.x * s + VERTEX.z * c);
			NORMAL.xz = vec2(NORMAL.x * c - NORMAL.z * s, NORMAL.x * s + NORMAL.z * c);
		}
		// a bent stalk does not get longer: the top sinks a little as it leans
		off.y -= dot(off.xz, off.xz) / max(VERTEX.y + 0.05, 0.05) * 0.5 * step(0.01, k);
		VERTEX += off;
	}
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = (MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz;
}

// same pattern as shaders/terrain.gdshader
float caustic(vec2 p, float t) {
	float c = 0.0;
	vec2 q = p * 0.55;
	for (int i = 0; i < 3; i++) {
		float fi = float(i);
		q += vec2(sin(q.y * 1.7 + t * 0.8 + fi), cos(q.x * 1.3 - t * 0.7 + fi * 2.0)) * 0.45;
		c += 1.0 / (1.0 + 40.0 * abs(sin(q.x + q.y + t * 0.3)));
	}
	return clamp(c, 0.0, 1.0);
}

void fragment() {
	vec4 c = albedo * texture(texture_albedo, UV);
#ifdef REEF_SCISSOR
	if (c.a < alpha_scissor) discard;
#endif
	vec3 col = c.rgb;
	vec3 nw = normalize(wnrm) * (FRONT_FACING ? 1.0 : -1.0);
	// under water: the terrain's blue-green tint with depth (a little lighter, the reef keeps its colours)
	// and its moving caustics on the upward-facing parts
	float uw = smoothstep(-0.05, -0.7, wpos.y);
	float depth = clamp(-wpos.y / 25.0, 0.0, 1.0);
	col = mix(col, col * vec3(0.62, 0.9, 0.94), (0.3 + depth * 0.45) * uw * tint);
	float cs = caustic(wpos.xz, m19_reef_time) * (1.0 - depth) * smoothstep(0.0, 0.7, nw.y) * uw;
	col += vec3(0.6, 0.8, 0.75) * cs * 0.32;
	ALBEDO = col;
	ROUGHNESS = roughness * (dot(roughness_channel, vec4(1.0)) > 0.0 ? dot(texture(texture_roughness, UV), roughness_channel) : 1.0);
	SPECULAR = specular;
	if (normal_scale > 0.0) {
		NORMAL_MAP = texture(texture_normal, UV).rgb;
		NORMAL_MAP_DEPTH = normal_scale;
	}
	BACKLIGHT = col * backlight;
}
