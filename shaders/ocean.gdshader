shader_type spatial;
render_mode cull_disabled, depth_draw_never, specular_schlick_ggx;

// Must match scripts/waves.gd
uniform float wtime = 0.0;
uniform float amp_scale = 1.0;
uniform float tide_y = 0.0;   // --- M23 tides
uniform vec3 deep_color : source_color = vec3(0.02, 0.16, 0.28);
uniform vec3 shallow_color : source_color = vec3(0.08, 0.55, 0.6);
uniform vec3 foam_color : source_color = vec3(0.92, 0.96, 0.98);
uniform sampler2D depth_tex : hint_depth_texture, filter_linear;
uniform sampler2D screen_tex : hint_screen_texture, filter_linear;
uniform sampler2D noise_tex : repeat_enable, filter_linear_mipmap;
uniform float underwater = 0.0;
uniform float debug_mode = 0.0;
// --- M19 reef: sea-depth map of the islands' shallows (scripts/reef_life.gd, make_bathy): one layer per island over
// its terrain square (the drawn terrain heights), bathy_rect = (centre x, centre z, half size, layer) of the
// BATHY_N islands nearest to the camera
uniform sampler2DArray bathy_tex : filter_linear, repeat_disable;
uniform vec4 bathy_rect[8];
uniform int bathy_n = 0;
uniform float trans_gain = 0.92;   // light coming up through the surface (emission)

float bathy_floor(vec2 p) {
	float h = -28.0;   // Game.SEA_FLOOR
	for (int i = 0; i < 8; i++) {
		if (i >= bathy_n) break;
		vec4 r = bathy_rect[i];
		vec2 uv = (p - r.xy) / (2.0 * r.z) + 0.5;
		if (uv.x > 0.0 && uv.x < 1.0 && uv.y > 0.0 && uv.y < 1.0)
			h = max(h, textureLod(bathy_tex, vec3(uv, r.w), 0.0).r);
	}
	return h;
}
// --- end M19 reef

varying vec3 wpos;
varying float crest;

const vec4 W0 = vec4(1.0, 0.3, 0.32, 23.0); const float S0 = 3.2;
const vec4 W1 = vec4(0.6, 1.0, 0.20, 13.0); const float S1 = 2.4;
const vec4 W2 = vec4(-0.4, 0.9, 0.12, 7.5); const float S2 = 1.9;
const vec4 W3 = vec4(0.9, -0.6, 0.06, 4.1); const float S3 = 1.3;

void wave(vec4 w, float s, vec2 p, inout float h, inout vec2 grad) {
	vec2 d = normalize(w.xy);
	float k = 6.2831853 / w.w;
	float ph = k * dot(d, p) - k * s * wtime;
	h += w.z * sin(ph);
	grad += w.z * k * cos(ph) * d;
}

void vertex() {
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float h = 0.0; vec2 g = vec2(0.0);
	wave(W0, S0, wp.xz, h, g); wave(W1, S1, wp.xz, h, g);
	wave(W2, S2, wp.xz, h, g); wave(W3, S3, wp.xz, h, g);
	// flatten waves with distance: avoids folded back-faces at the horizon and gaps to the far ring
	float cam_d = length(wp.xz - (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xz);
	float dfade = 1.0 - smoothstep(140.0, 330.0, cam_d);
	h *= amp_scale * dfade; g *= amp_scale * dfade;
	VERTEX.y += h + tide_y;
	wpos = wp + vec3(0.0, h + tide_y, 0.0);
	crest = h;
	NORMAL = normalize(vec3(-g.x, 1.0, -g.y));
}

void fragment() {
	// detail normals from scrolling noise
	vec2 uv1 = wpos.xz * 0.05 + vec2(wtime * 0.02, wtime * 0.013);
	vec2 uv2 = wpos.xz * 0.11 - vec2(wtime * 0.017, -wtime * 0.021);
	float n1 = texture(noise_tex, uv1).r; float n2 = texture(noise_tex, uv2).r;
	float nx = texture(noise_tex, uv1 + vec2(0.01, 0.0)).r - n1 + texture(noise_tex, uv2 + vec2(0.01, 0.0)).r - n2;
	float nz = texture(noise_tex, uv1 + vec2(0.0, 0.01)).r - n1 + texture(noise_tex, uv2 + vec2(0.0, 0.01)).r - n2;
	vec3 n_world = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz + vec3(nx, 0.0, nz) * 1.1);
	NORMAL = normalize((VIEW_MATRIX * vec4(n_world, 0.0)).xyz);

	float depth_raw = texture(depth_tex, SCREEN_UV).r;
	vec4 ndc = vec4(SCREEN_UV * 2.0 - 1.0, depth_raw, 1.0);
	vec4 view = INV_PROJECTION_MATRIX * ndc; view.xyz /= view.w;
	float scene_dist = -view.z;
	float surf_dist = -VERTEX.z;
	// vertical water depth under this pixel (stable at grazing angles, unlike view-ray thickness)
	vec3 scene_w = (INV_VIEW_MATRIX * vec4(view.xyz, 1.0)).xyz;
	float thick = max(wpos.y - scene_w.y, 0.0);
	bool hit_ok = !(depth_raw < 0.000001 || scene_dist > 2500.0 || scene_dist < surf_dist - 0.05);   // --- M19 reef
	if (!hit_ok) thick = 60.0;
	// --- M19 reef: turquoise halo fix. Seen at a grazing angle, the sea bed the depth buffer finds behind this pixel
	// lies far away (on an island's slope, a few metres deep) and says nothing about the depth here: the whole sea in
	// front of an island looked shallow out to the edge of its terrain square, a bright turquoise rectangle. Where
	// the bottom point lies far behind the pixel compared with its depth (grazing) the colour takes the depth under
	// the pixel from the sea-depth map (never shallower than the depth buffer says); thick stays the depth-buffer
	// value for the foam. Away from islands the map is the open-sea floor.
	float graze = 0.0;
	float thick_c = thick;
	if (bathy_n > 0) {
		float thick_map = max(wpos.y - bathy_floor(wpos.xz), 0.0);
		float behind = length(scene_w.xz - wpos.xz);
		graze = hit_ok ? smoothstep(3.0, 7.0, behind / max(thick, 0.05)) * smoothstep(4.0, 12.0, behind) : 1.0;
		thick_c = mix(thick, hit_ok ? max(thick, thick_map) : thick_map, graze);
	}
	float shallow = exp(-thick_c * 0.16);
	// depth-buffer precision is poor far away and the far-ocean ring overlaps: no shallow look there (the depth map
	// has no such limit: its shallows fade out much further away)
	shallow *= 1.0 - smoothstep(mix(120.0, 350.0, graze), mix(300.0, 1100.0, graze), surf_dist);

	vec3 col = mix(deep_color, shallow_color, clamp(shallow * 0.9, 0.0, 1.0));
	// light passing through thin wave crests (subsurface look), subtle
	col += shallow_color * 0.18 * smoothstep(0.1, 0.6, crest / max(amp_scale, 0.3)) * (1.0 - shallow);
	// refraction of things below
	vec2 ruv = SCREEN_UV + n_world.xz * 0.02;
	vec3 below = texture(screen_tex, ruv).rgb;
	if (!hit_ok && bathy_n > 0) below = vec3(0.5, 0.55, 0.46);   // --- M19 reef: nothing behind (sky): a sandy bed
	// clear water: the bottom shows through, tinted turquoise with depth (Beer-Lambert-ish absorption)
	vec3 absorb = exp(-thick_c * vec3(0.55, 0.12, 0.09));   // --- M19 reef: thick_c (was thick)
	// --- M19 reef: what shows through the surface was already lit where it came from (the screen copy): it goes out
	// as emission instead of albedo lit a second time by the sun and the sky. That double lighting made everything
	// under a thin layer of water glow pale (the raft's half-sunk logs, rocks at the waterline). Less of it comes
	// through at grazing angles, where the surface mirrors the sky (Fresnel).
	float tw = clamp(shallow * 1.05, 0.0, 0.92);
	float ndv = clamp(dot(NORMAL, VIEW), 0.0, 1.0);
	float fres = 0.02 + 0.98 * pow(1.0 - ndv, 5.0);
	// --- M21 polish: calm the pale emission on half-submerged raft logs seen from a very low viewpoint
	float low_damp = mix(0.68, 1.0, clamp(smoothstep(0.05, 0.45, thick) + ndv * 1.4, 0.0, 1.0));
	vec3 trans = below * absorb * vec3(0.7, 0.93, 0.95) * tw * (1.0 - fres) * trans_gain * low_damp;   // a little water tint even when thin
	col = mix(col, shallow_color * (1.0 - absorb.g) * 0.35, tw);

	// foam: thin, broken lines at the shore and fine streaks on high crests (storms) only
	float fn1 = texture(noise_tex, wpos.xz * 1.6 + vec2(wtime * 0.03, -wtime * 0.02)).r;
	float fn2 = texture(noise_tex, wpos.xz * 4.5 - vec2(wtime * 0.05)).r;
	// Shore foam is a band a few tens of cm wide measured along the beach, not in water depth: on a
	// gentle slope a depth band is metres wide and turns into a solid white strip. The horizontal
	// distance to the waterline is estimated as depth / bottom slope, the slope coming from screen-space
	// derivatives of the reconstructed bottom position.
	vec3 bdx = dFdx(scene_w);
	vec3 bdy = dFdy(scene_w);
	float slope = max(abs(bdx.y) / max(length(bdx.xz), 1e-3), abs(bdy.y) / max(length(bdy.xz), 1e-3));
	float run = thick / clamp(slope, 0.03, 4.0);
	// never thinner than ~2 pixels, so the line does not shimmer in the distance
	float pix = length(fwidth(wpos.xz));
	float near_shore = step(0.001, thick) * smoothstep(0.35, 0.1, thick) * (1.0 - smoothstep(60.0, 160.0, surf_dist));
	// slow swash: each wash runs up the sand and drains, phase varies along the beach
	float fb = texture(noise_tex, wpos.xz * 0.07 + vec2(wtime * 0.004)).r;
	float swash = 0.5 + 0.5 * sin(wtime * 0.85 + fb * 9.0);
	float bw = max(0.12 + 0.22 * swash, pix * 2.0);
	// --- M18 foam: round things standing in the water (mangrove roots, rocks, trunks, animals) the bottom behind
	// the surface is near vertical and the depth band became a thick bright "sock" round each of them. There the
	// distance to the waterline is the horizontal distance from this water pixel to the hit point on the object;
	// the ring is thin (2-5 cm), soft, faint, and has no receding second line. Gentle beaches are unchanged.
	// steepness from the bottom's own normal (cross product of its screen derivatives): exact for any view angle,
	// so a sandy beach seen edge-on never counts as steep
	vec3 bn = cross(bdx, bdy);
	float bnl = length(bn);
	float bny = bnl > 1e-9 ? abs(bn.y) / bnl : 1.0;
	float steep = smoothstep(0.6, 0.3, bny);
	run = mix(run, max(run, length(scene_w.xz - wpos.xz)), steep);
	bw = mix(bw, max(0.025 + 0.025 * swash, pix * 1.2), steep);
	float lip = 1.0 - smoothstep(0.0, bw, run);                                   // the lapping edge
	float trail = (1.0 - smoothstep(0.0, max(0.1, pix * 2.0), abs(run - (0.35 + 0.55 * (1.0 - swash))))) * swash; // receding second line
	trail *= 1.0 - steep;
	float brk = smoothstep(0.38, 0.62, fn1 * 0.75 + fn2 * 0.45);                   // broken, lacy pattern
	float shore_foam = near_shore * (lip * mix(0.3, 0.85, brk) + trail * 0.45 * brk);
	shore_foam *= mix(1.0, 0.35, steep);
	float crest_foam = smoothstep(0.55, 0.85, crest / max(amp_scale, 0.3)) * smoothstep(0.55, 0.75, fn1 * 0.6 + fn2 * 0.6);
	float foam = clamp(shore_foam * 0.9 + crest_foam * 0.7, 0.0, 1.0);
	col = mix(col, foam_color, foam);
	trans *= 1.0 - foam;   // --- M19 reef

	ALBEDO = col;
	EMISSION = debug_mode > 0.5 ? vec3(0.0) : trans;   // --- M19 reef
	if (debug_mode > 3.5) { ALBEDO = vec3(clamp(thick_c / 10.0, 0.0, 1.0), graze, clamp(thick / 10.0, 0.0, 1.0)); }   // --- M19 reef: debug view
	else if (debug_mode > 2.5) { ALBEDO = vec3(steep, bny, clamp(run, 0.0, 1.0)); }   // --- M18 foam: debug view
	else if (debug_mode > 1.5) { ALBEDO = vec3(clamp(scene_dist / 50.0, 0.0, 1.0), clamp(surf_dist / 50.0, 0.0, 1.0), clamp(depth_raw * 100.0, 0.0, 1.0)); }
	else if (debug_mode > 0.5) { ALBEDO = vec3(clamp(thick / 10.0, 0.0, 1.0), shallow, 0.0); }
	ROUGHNESS = mix(0.06, 0.8, foam);
	METALLIC = 0.0;
	SPECULAR = 0.6;
	if (!FRONT_FACING && underwater > 0.5) {
		ALBEDO = shallow_color * 0.6;
		EMISSION = vec3(0.0);   // --- M19 reef
		NORMAL = -NORMAL;
		ROUGHNESS = 1.0;
		SPECULAR = 0.0;
	}
	ALPHA = 1.0;
}
