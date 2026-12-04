shader_type spatial;
render_mode diffuse_burley;
// Island terrain: 4 tiling PBR ground materials (sand, grass, rock, mud) blended by per-vertex weights
// (CUSTOM0), tinted by the biome vertex colour; triplanar rock, wet sand band and underwater caustics.
// --- M18 terrain: the rock is triplanar for albedo AND normals: cliff faces (side projections) use the bedded
// "rock" texture with a slow world-space warp of its uvs (the beds undulate differently along a cliff, so the 7 m
// tile does not repeat visibly), the top projection the strata-free "rocktop" texture at two scales. Normals are
// perturbed in world space (no mesh tangents needed: the terrain mesh has none) and every material gets macro
// brightness / hue variation and a varying two-scale mix against tiling.
uniform sampler2D noise_tex : repeat_enable, filter_linear_mipmap;
uniform sampler2D sand_alb : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D sand_nrm : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D grass_alb : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D grass_nrm : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D rock_alb : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D rock_nrm : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D rocktop_alb : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D rocktop_nrm : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D mud_alb : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D mud_nrm : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform float wtime = 0.0;
uniform float amp_scale = 1.0;
uniform float normal_strength = 1.0;
varying vec3 wpos;
varying vec3 wnorm;
varying vec4 wts;

const vec3 REF_SAND = vec3(0.87, 0.79, 0.57);
const vec3 REF_GRASS = vec3(0.37, 0.57, 0.22);
const vec3 REF_ROCK = vec3(0.5, 0.48, 0.44);
const vec3 REF_MUD = vec3(0.5, 0.42, 0.3);
const float ROCK_SIDE = 7.0;   // m per cliff tile (6 beds)
const float ROCK_TOP = 5.0;    // m per rock-top tile

uniform float sea_floor = -28.0;   // Game.SEA_FLOOR

void vertex() {
	// --- M18 terrain: the flat outer sea bed lies exactly on the SeaFloor plane (world.gd) and z-fought with it in
	// big flickering squares: sink it a little so the plane covers it
	if ((MODEL_MATRIX * vec4(VERTEX, 1.0)).y < sea_floor + 0.02) VERTEX.y -= 0.35;
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnorm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	wts = CUSTOM0;
}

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

// two-scale sampling hides tiling repetition; the share of the large scale varies over the ground (m)
vec4 tex2(sampler2D t, vec2 uv, float m) {
	return mix(texture(t, uv), texture(t, uv * 0.27 + vec2(0.37, 0.71)), m);
}

// tangent-space normal sample (OpenGL style: +G = image up = -v)
vec3 nrm2(sampler2D t, vec2 uv) {
	return texture(t, uv).rgb * 2.0 - 1.0;
}

// world-space offset of the normal for a planar projection with u along axis a and v along axis b
vec3 noff(vec3 ts, vec3 a, vec3 b) {
	return a * ts.x - b * ts.y;
}

void fragment() {
	vec4 w = wts;
	w.x = max(w.x, 0.0);
	float wsum = max(w.x + w.y + w.z + w.w, 0.001);
	w /= wsum;
	// sharpen transitions using texture height so grass "eats" into sand irregularly
	float hn = texture(noise_tex, wpos.xz * 0.6).r;
	w.y = clamp(w.y + (hn - 0.5) * 0.6 * w.y * (1.0 - w.y) * 4.0, 0.0, 1.0);
	// world-space patch fields: ~3 m (n1) and ~12 m (pn) blobs drive all ground variation below
	float n1 = texture(noise_tex, wpos.xz * 0.04).r;
	float pn = texture(noise_tex, wpos.xz * 0.011 + vec2(0.31, 0.77)).r;
	w.x = max(1.0 - w.y - w.z - w.w, 0.0);
	// sand shows through thin grass in patches on the lower slopes behind the beach
	float lowland = 1.0 - smoothstep(2.0, 4.5, wpos.y);
	float bare = smoothstep(0.53, 0.68, n1 * 0.6 + hn * 0.4 + (0.5 - pn) * 0.4) * lowland * 0.85;
	float mix2 = clamp(0.2 + 0.45 * pn + 0.2 * (n1 - 0.5), 0.12, 0.6);   // --- M18 terrain: varying two-scale share

	vec2 uvs = wpos.xz / 3.0;
	vec2 uvg = wpos.xz / 2.5;
	vec2 uvm = wpos.xz / 2.0;
	vec4 sa = tex2(sand_alb, uvs, mix2);
	vec4 ga = tex2(grass_alb, uvg, mix2);
	vec4 ma = tex2(mud_alb, uvm, mix2);
	vec3 noff_sum = noff(nrm2(sand_nrm, uvs), vec3(1, 0, 0), vec3(0, 0, 1)) * w.x
		+ noff(nrm2(grass_nrm, uvg), vec3(1, 0, 0), vec3(0, 0, 1)) * w.y
		+ noff(nrm2(mud_nrm, uvm), vec3(1, 0, 0), vec3(0, 0, 1)) * w.w;

	// --- M18 terrain: triplanar rock (only where there is rock)
	vec4 ra = vec4(0.5, 0.48, 0.44, 0.85);
	if (w.z > 0.003) {
		vec3 bw = pow(abs(wnorm), vec3(4.0)); bw /= (bw.x + bw.y + bw.z);
		// slow warp of the cliff uvs: beds rise and fall over tens of metres and their texture position drifts
		float wa = texture(noise_tex, wpos.xz * 0.006 + vec2(0.13, 0.57)).r;
		float wb = texture(noise_tex, wpos.xz * 0.009 + vec2(0.71, 0.29)).r;
		vec2 swarp = vec2(wa * 2.3, (wb - 0.5) * 0.8);
		vec3 rn = vec3(0.0);
		vec4 rs = vec4(0.0);
		if (bw.x > 0.01) {
			vec2 uvx = wpos.zy / ROCK_SIDE + swarp;
			rs += texture(rock_alb, uvx) * bw.x;
			rn += noff(nrm2(rock_nrm, uvx), vec3(0, 0, 1), vec3(0, 1, 0)) * bw.x;
		}
		if (bw.z > 0.01) {
			vec2 uvz = wpos.xy / ROCK_SIDE + vec2(swarp.x * 0.7 + 0.37, swarp.y);
			rs += texture(rock_alb, uvz) * bw.z;
			rn += noff(nrm2(rock_nrm, uvz), vec3(1, 0, 0), vec3(0, 1, 0)) * bw.z;
		}
		if (bw.y > 0.01) {
			vec2 uvt = wpos.xz / ROCK_TOP;
			rs += mix(texture(rocktop_alb, uvt), texture(rocktop_alb, uvt * 0.31 + vec2(0.53, 0.19)), mix2) * bw.y;
			rn += noff(nrm2(rocktop_nrm, uvt), vec3(1, 0, 0), vec3(0, 0, 1)) * bw.y;
		}
		// renormalise the partial sums (projections under 1 % were skipped)
		float bsum = (bw.x > 0.01 ? bw.x : 0.0) + (bw.y > 0.01 ? bw.y : 0.0) + (bw.z > 0.01 ? bw.z : 0.0);
		ra = rs / max(bsum, 0.001);
		rn /= max(bsum, 0.001);
		// macro variation: big weathered patches, some warmer / greyer
		float rm = texture(noise_tex, wpos.xz * 0.017 + wpos.y * vec2(0.011, 0.007) + vec2(0.4, 0.1)).r;
		ra.rgb *= mix(vec3(1.08, 1.02, 0.94), vec3(0.88, 0.9, 0.93), smoothstep(0.3, 0.7, rm)) * (0.9 + 0.2 * n1);
		noff_sum += rn * w.z;
	}

	vec3 vcol = pow(COLOR.rgb, vec3(2.2));
	vec3 ref = pow(REF_SAND, vec3(2.2)) * w.x + pow(REF_GRASS, vec3(2.2)) * w.y + pow(REF_ROCK, vec3(2.2)) * w.z + pow(REF_MUD, vec3(2.2)) * w.w;
	vec3 tint = mix(vec3(1.0), clamp(vcol / max(ref, vec3(0.02)), vec3(0.25), vec3(2.0)), 0.6);
	// grass grading: a little desaturated and warmer than the raw texture, with darker lush patches
	// and dry yellow-olive patches from the world-space noise (cheap: two extra noise taps above).
	// --- M18 terrain: tinted first, then graded. Where the biome's grass colour is far from the texture's green
	// (grey-olive on rocky islands) the per-channel tint is magenta and turned the soil between the blades and the
	// dry patches pink: there the grass takes the vertex colour's hue with the texture's brightness detail instead.
	vec3 g = ga.rgb * tint;
	float vl = max(dot(vcol, vec3(0.3, 0.59, 0.11)), 0.001);
	vec3 rg = pow(REF_GRASS, vec3(2.2));
	float hue_off = length(vcol / vl - rg / dot(rg, vec3(0.3, 0.59, 0.11)));
	g = mix(g, vec3(dot(g, vec3(0.3, 0.59, 0.11))) * vcol / vl, clamp(hue_off * 1.5, 0.0, 0.8));
	// rock keeps its own colour: only the biome's brightness (dark volcanic rock), never its grass hue
	float lrk = dot(vcol, vec3(0.3, 0.59, 0.11)) / max(dot(ref, vec3(0.3, 0.59, 0.11)), 0.02);
	vec3 rtint = vec3(mix(1.0, clamp(lrk, 0.15, 1.6), 0.65));
	float gl = dot(g, vec3(0.3, 0.59, 0.11));
	g = mix(vec3(gl), g, 0.72) * vec3(1.07, 1.0, 0.82);
	float dry = smoothstep(0.56, 0.74, pn + (n1 - 0.5) * 0.45);
	float lush = smoothstep(0.42, 0.24, pn + (n1 - 0.5) * 0.35);
	g = mix(g, g * vec3(0.74, 0.8, 0.66), lush * 0.75);
	g = mix(g, vec3(gl * 1.18) * vec3(1.22, 1.08, 0.6), dry * 0.55);
	// sandy soil for the bare patches, darkened like the island's own ground (volcanic, jungle)
	float lr = dot(vcol, vec3(0.3, 0.59, 0.11)) / max(dot(ref, vec3(0.3, 0.59, 0.11)), 0.02);
	vec3 soil = sa.rgb * mix(1.0, clamp(lr, 0.3, 1.5), 0.6) * vec3(0.93, 0.88, 0.8);
	vec3 col = (sa.rgb * w.x + ma.rgb * w.w) * tint + ra.rgb * rtint * w.z + mix(g, soil, bare) * w.y;
	float rough = sa.a * w.x + ga.a * w.y + ra.a * w.z + ma.a * w.w;
	// large-scale variation
	col *= 0.88 + 0.24 * n1;

	// --- M18 terrain: world-space normal (was NORMAL_MAP, which needs mesh tangents)
	vec3 nw = normalize(wnorm + noff_sum * normal_strength);
	NORMAL = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz);

	// wet sand band near the waterline
	float wet = smoothstep(0.9, 0.0, wpos.y) * smoothstep(-1.4, -0.4, wpos.y);
	col *= 1.0 - 0.3 * wet;
	rough = mix(rough, 0.35, wet);
	// underwater: blue-green tint with depth and moving caustics, faded in over the first ~0.7 m so the
	// sea bed seen through very shallow water has no hard line where the tint starts
	float uw = smoothstep(-0.05, -0.7, wpos.y);
	if (uw > 0.0) {
		float depth = clamp(-wpos.y / 25.0, 0.0, 1.0);
		col = mix(col, col * vec3(0.6, 0.88, 0.92), (0.4 + depth * 0.45) * uw);
		float c = caustic(wpos.xz, wtime) * (1.0 - depth) * max(wnorm.y, 0.0) * uw;
		col += vec3(0.6, 0.8, 0.75) * c * 0.4;
	}
	ALBEDO = col;
	ROUGHNESS = rough;
	SPECULAR = 0.35;
}
