shader_type spatial;
// --- M19 hazards: jellyfish. The model's UV.y runs from 0 at the top of the bell to 1 at the tentacle tips (the bell
// rim lies at about bell_v). The bell contracts in a sharp pulse and relaxes slowly; the tentacles trail the pulse,
// drawn in while it pushes and waving out to the tips. The glassy body is see-through in its middle and dense at its
// grazing edges (fresnel), lets the light through (backlight) and glows faintly at night ("glow", set by World).
render_mode blend_mix, depth_draw_never, cull_disabled, specular_schlick_ggx;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform vec4 tint : source_color = vec4(1.0, 0.97, 1.0, 1.0);
uniform float bell_v = 0.17;          // UV.y of the bell rim
uniform float pulse_hz = 0.7;         // contractions per second
uniform float alpha_mul = 0.9;
uniform float glow = 0.0;             // 0 by day .. 1 at night (World, M19 hazards)
uniform vec3 glow_col : source_color = vec3(0.42, 0.72, 1.0);
instance uniform float phase = 0.0;
instance uniform float pulse = 1.0;   // 1 alive .. 0 limp (dead)
instance uniform float fade = 1.0;    // 1 .. 0 while a dead one fades away

varying float v_v;
varying float v_c;
varying vec3 v_wpos;   // --- M19 verify
uniform vec3 water_col : source_color = vec3(0.03, 0.26, 0.32);   // --- M19 verify: seen from above, through the water

void vertex() {
	float v = UV.y;
	v_v = v;
	float t = TIME * pulse_hz * 6.2831853 + phase;
	// sharp contraction (a fraction of the cycle), slow recovery
	float c = pow(0.5 + 0.5 * sin(t), 4.0) * pulse;
	v_c = c;
	float bell = 1.0 - smoothstep(bell_v * 0.8, bell_v * 1.35, v);       // 1 on the bell
	float rim = smoothstep(bell_v * 0.15, bell_v, v) * bell;             // grows towards the rim
	VERTEX.xz *= 1.0 - c * 0.24 * rim;
	VERTEX.y += c * 0.025 * bell - c * 0.02 * rim;                        // the rim pulls in and down, the top lifts
	// tentacles and oral arms: drawn in behind the push, waving with a lag that grows to the tips
	float tw = smoothstep(bell_v * 0.9, 1.0, v);
	float lag = t - 2.2 - v * 4.5;
	float sway = tw * tw * (0.35 + 0.65 * pulse);
	VERTEX.xz *= 1.0 - (pow(0.5 + 0.5 * sin(lag), 4.0) * pulse) * 0.18 * tw;
	VERTEX.x += (sin(lag * 0.5 + VERTEX.z * 7.0 + phase) * 0.045 + sin(TIME * 0.7 + v * 6.0 + phase) * 0.03) * sway;
	VERTEX.z += (cos(lag * 0.45 + VERTEX.x * 7.0 + phase * 1.3) * 0.045 + cos(TIME * 0.55 + v * 5.0 + phase) * 0.03) * sway;
	// a limp body sinks into a droop: the bell flattens, the tentacles fall slack
	VERTEX.y -= (1.0 - pulse) * 0.06 * tw;
	v_wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;   // --- M19 verify
}

void fragment() {
	vec4 tx = texture(albedo_tex, UV);
	vec3 base = tx.rgb * tint.rgb;
	float nv = clamp(abs(dot(NORMAL, VIEW)), 0.0, 1.0);
	float fres = pow(1.0 - nv, 2.2);
	float bell = 1.0 - smoothstep(bell_v * 0.8, bell_v * 1.35, v_v);
	ALBEDO = base * 0.85;
	ROUGHNESS = 0.15;
	SPECULAR = 0.55;
	BACKLIGHT = base * 0.75;
	// the bell's edge and the tentacles' glint catch the light; the gonads (texture) show through a clear body
	// at night a faint cold glow: the rim and the grazing edges of the bell, brighter with each contraction, and the
	// tentacles as thin glowing threads (the glow also makes the body a little more opaque, or it would not show)
	float lit = glow * (0.45 + 1.5 * fres + 0.9 * v_c * bell);
	EMISSION = base * (0.05 + 0.12 * fres) + glow_col * lit + base * glow * 0.25;
	float a = tx.a * alpha_mul * (0.38 + 0.72 * fres) * (0.85 + 0.25 * bell);
	a += glow * smoothstep(0.05, 0.3, tx.a) * (0.12 + 0.3 * fres);
	// --- M19 verify: drawn after the sea (render_priority 1). From above the water the jellyfish lies under the
	// surface: the water over it absorbs and tints it, and at grazing angles the surface mirrors the sky instead
	vec3 cam_w = INV_VIEW_MATRIX[3].xyz;
	float from_above = smoothstep(-0.25, 0.25, cam_w.y);
	vec3 to_frag = normalize(v_wpos - cam_w);
	float wd = max(-v_wpos.y, 0.0);
	float surf = 0.02 + 0.98 * pow(1.0 - clamp(-to_frag.y, 0.0, 1.0), 5.0);
	float through = exp(-wd * 0.45) * (1.0 - surf);
	ALBEDO = mix(ALBEDO, water_col, from_above * (1.0 - exp(-wd * 0.6)) * 0.7);
	EMISSION *= mix(1.0, 0.35 + 0.65 * exp(-wd * 0.4), from_above);
	a *= mix(1.0, through, from_above);
	ALPHA = clamp(a, 0.0, 0.92) * fade;
}
