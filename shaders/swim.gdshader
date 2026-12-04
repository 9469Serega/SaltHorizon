shader_type spatial;
// Procedural swimming for sea creatures: a travelling wave bends the tail (sway)
// or flaps the wing tips (flap). Keeps the Blender texture of the original material.
uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform bool has_tex = false;
uniform vec4 albedo : source_color = vec4(1.0);
uniform float roughness = 0.8;
uniform float metallic = 0.0;
uniform vec3 emission : source_color = vec3(0.0);
uniform float half_len = 1.5;   // half body length along Z (nose at -Z)
uniform float half_wid = 0.5;   // half width along X (for flap)
uniform float amp = 0.2;
uniform float freq = 5.0;
uniform float wave = 2.0;
uniform int mode = 0;           // 0 sway (fish/shark), 1 flap (ray/turtle), 2 slither (eel/snake), 3 tentacles (octopus)
instance uniform float swim = 1.0;
instance uniform float phase = 0.0;
instance uniform float clock = -1.0;   // >= 0: stroke clock (rad) driven by the creature script, else TIME * freq
instance uniform float rear = 0.0;     // slither: raise (+) or flatten (-) the parts above the ground (snake neck)
instance uniform float flap_in = 0.0;  // flap: inner fraction of the half width that stays rigid (turtle shell)
instance uniform float grip = 0.0;     // tentacles: 0 relaxed .. 1 arms curled up and in around prey above the mantle
instance uniform float jet = 0.0;      // tentacles: 0 spread .. 1 arms swept back into a trailing bundle (fleeing)

// --- M17 apex: octopus arms. The arms radiate over the XZ plane from the arm crown (radius ARM_ROOT) and lie
// along the ground, so the distance from the mantle axis is the distance along the arm. Waves travel out to
// the tips and grow with that distance (the root barely moves, the tips wave and curl); "grip" bends every
// arm up along an arc of constant curvature (thickness turns with it), "jet" swings them back behind the body.
const float ARM_ROOT = 0.24;
void tentacles(inout vec3 v, inout vec3 n, float t) {
	float r = length(v.xz);
	float rn = clamp((r - ARM_ROOT) / max(half_len - ARM_ROOT, 0.1), 0.0, 1.0);   // 0 arm root .. 1 tip
	float arm_w = 1.0 - smoothstep(0.22, 0.34, v.y);                             // arms lie low, the mantle sac is high
	if (rn <= 0.0 || arm_w <= 0.0) {
		if (v.y > 0.2) v.xz *= 1.0 + 0.035 * sin(TIME * 1.4 + phase) * swim;     // the mantle breathes
		return;
	}
	float a = atan(v.z, v.x);
	float arm = a * 4.0;                     // neighbouring arms move out of step
	float w = rn * rn * arm_w;
	float curl = (sin(t * 0.6 + arm + 1.3) * 0.45 + sin(t * 1.3 - rn * wave * 2.0 + arm) * 0.25) * w * swim;
	float da = atan(sin(1.5707963 - a), cos(1.5707963 - a));     // towards +Z (behind the head)
	float turn = curl + da * jet * smoothstep(0.0, 0.5, rn) * 0.85 * arm_w;
	a += turn;
	n.xz = vec2(n.x * cos(turn) - n.z * sin(turn), n.x * sin(turn) + n.z * cos(turn));
	float s = r - ARM_ROOT;                  // arc length from the arm root
	float k = grip * arm_w * 1.55 + 0.0001;  // curvature (rad / m)
	float th = k * s;
	float dy = v.y;                          // height above the arm's underside
	float rad = ARM_ROOT + sin(th) / k - sin(th) * dy;
	float up = (1.0 - cos(th)) / k + cos(th) * dy;
	float lift = sin(t - rn * wave * 3.0 + arm) * amp * w * swim * (1.0 - 0.6 * jet);
	v.x = cos(a) * rad;
	v.z = sin(a) * rad;
	v.y = up + lift + jet * 0.08 * rn * arm_w;
	vec2 e = vec2(cos(a), sin(a));          // the bend turns the normal in the radial / vertical plane
	float nr = dot(n.xz, e);
	vec2 nt = n.xz - e * nr;
	float nr2 = nr * cos(th) - n.y * sin(th);
	n.y = nr * sin(th) + n.y * cos(th);
	n.xz = nt + e * nr2;
}

void vertex() {
	float ph = phase + float(INSTANCE_ID) * 1.7;
	float t = (clock >= 0.0 ? clock : TIME * freq) + ph;
	float u = clamp(VERTEX.z / half_len, -1.0, 1.0);          // -1 nose, +1 tail
	if (mode == 0) {
		float w = pow(max(u + 0.35, 0.0) / 1.35, 2.0);
		VERTEX.x += sin(t - u * wave) * amp * w * swim;
		VERTEX.x -= sin(t) * amp * 0.12 * (1.0 - w) * swim;   // head counter-sway
	} else if (mode == 1) {
		float ax = (abs(VERTEX.x) / half_wid - flap_in) / max(1.0 - flap_in, 0.05);
		float w = pow(clamp(ax, 0.0, 1.0), 1.6);
		VERTEX.y += sin(t - u * wave * 0.5) * amp * w * swim;
	} else if (mode == 3) {
		tentacles(VERTEX, NORMAL, t);
	} else if (mode == 4) {
		// --- M22 fauna: vertical fluke stroke (dolphin, whale)
		float w = pow(max(u + 0.30, 0.0) / 1.30, 2.0);
		VERTEX.y += sin(t - u * wave) * amp * w * swim;
		VERTEX.y -= sin(t) * amp * 0.10 * (1.0 - w) * swim;
	} else {
		VERTEX.x += sin(t - u * wave) * amp * (0.35 + 0.65 * (u * 0.5 + 0.5)) * swim;
		if (rear != 0.0) {
			float k = max(VERTEX.y - half_len * 0.15, 0.0);
			VERTEX.y += rear * k;
			VERTEX.z += rear * k * 0.45;
		}
	}
}

void fragment() {
	vec4 c = albedo;
	if (has_tex) c *= texture(albedo_tex, UV);
	ALBEDO = c.rgb;
	ROUGHNESS = roughness;
	METALLIC = metallic;
	EMISSION = emission;
}
