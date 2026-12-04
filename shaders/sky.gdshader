shader_type sky;
// Tropical sky: gradient, sun disk with halo, drifting cumulus clouds (fbm on a sky plane).
// --- M18 sky: sunrise / sunset glow around the sun's azimuth (Earth's shadow and a pink band opposite), clouds lit
// warm from below at dusk and by the moon at night, stars (hashed, twinkling low in the sky, hidden by clouds), a
// faint Milky Way, shooting stars, the moon (disc with phases lit by the real sun direction, halo) and the rainbow
// after rain. Night-only and rainbow work is skipped by uniform branches, and stars stay out of the radiance map.
uniform vec3 top_color : source_color = vec3(0.22, 0.45, 0.78);
uniform vec3 horizon_color : source_color = vec3(0.68, 0.8, 0.9);
uniform vec3 ground_color : source_color = vec3(0.05, 0.15, 0.25);
uniform float cover = 0.42;          // 0 clear .. 1 overcast
uniform vec2 cloud_offset = vec2(0.0);
uniform float day = 1.0;
uniform vec3 sun_tint : source_color = vec3(1.0, 0.95, 0.88);
uniform float bounce = 1.0;          // ground bounce in the radiance map (0 while the camera is under water)
// --- M18 sky
uniform vec3 sun_dir = vec3(0.0, 1.0, 0.0);   // towards the sun (below the horizon at night)
uniform float sun_energy = 1.25;
uniform float glow = 0.0;            // sunrise / sunset glow (0 by day, at night and in storms)
uniform float night = 0.0;           // star visibility
uniform mat3 star_rot = mat3(1.0);   // sky direction -> fixed star coordinates (the sky turns with the hours)
uniform float sky_time = 0.0;
uniform float pix_angle = 0.0018;    // radians per screen pixel (star and meteor width)
uniform vec3 moon_dir = vec3(0.0, -1.0, 0.0);
uniform float moon_bright = 0.0;     // 0..1: phase, altitude, clear sky
uniform float moon_show = 0.0;       // disc visibility (pale by day)
uniform float rainbow = 0.0;
uniform vec3 meteor_a = vec3(0.0, 1.0, 0.0);
uniform vec3 meteor_b = vec3(0.0, 1.0, 0.0);
uniform float meteor_t = -1.0;       // 0..1 while a shooting star crosses, < 0 none
uniform float flash = 0.0;           // lightning lights the clouds from inside
uniform vec3 flash_dir = vec3(1.0, 0.0, 0.0);   // horizontal direction of the bolt (the clouds light up most there)

const float MOON_R = 0.023;          // angular radius of the moon's disc (rad)

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
vec3 hash33(vec3 p) {
	p = fract(p * vec3(0.1031, 0.1030, 0.0973));
	p += dot(p, p.yxz + 33.33);
	return fract((p.xxy + p.yxx) * p.zyx);
}
float vnoise(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1, 0)), u.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), u.x), u.y);
}
float vnoise3(vec3 p) {
	vec3 i = floor(p); vec3 f = fract(p);
	vec3 u = f * f * (3.0 - 2.0 * f);
	float a = hash33(i).x, b = hash33(i + vec3(1, 0, 0)).x, c = hash33(i + vec3(0, 1, 0)).x, d = hash33(i + vec3(1, 1, 0)).x;
	float e = hash33(i + vec3(0, 0, 1)).x, g = hash33(i + vec3(1, 0, 1)).x, h = hash33(i + vec3(0, 1, 1)).x, k = hash33(i + vec3(1, 1, 1)).x;
	return mix(mix(mix(a, b, u.x), mix(c, d, u.x), u.y), mix(mix(e, g, u.x), mix(h, k, u.x), u.y), u.z);
}
float fbm(vec2 p) {
	float a = 0.5, s = 0.0;
	for (int i = 0; i < 6; i++) { s += a * vnoise(p); p = p * 2.03 + vec2(17.3, 9.1); a *= 0.5; }
	return s;
}

// One layer of stars: a hashed star in some cells of a 3D grid around the unit sphere.
vec3 star_layer(vec3 sd, float scale, float thr, float gain, float y) {
	vec3 c = floor(sd * scale);
	vec3 h = hash33(c);
	if (h.x < thr) return vec3(0.0);
	vec3 sp = normalize(c + 0.3 + 0.4 * hash33(c + 7.7));
	float dist = length(sd - sp);
	float r = max(pix_angle * 0.75, 0.0004);
	float b = gain * pow((h.x - thr) / (1.0 - thr), 3.0) + gain * 0.06;
	// twinkle: gentle overhead, stronger close to the horizon where the air is thick
	float tw = 1.0 + (0.12 + 0.6 * (1.0 - smoothstep(0.04, 0.4, y))) * sin(sky_time * (2.5 + 6.0 * h.z) + h.y * 40.0);
	vec3 tint = mix(vec3(1.0, 0.8, 0.62), vec3(0.7, 0.82, 1.0), h.y);
	tint = mix(vec3(1.0), tint, 0.35 + 0.65 * h.z);
	return tint * b * tw * exp(-dist * dist / (r * r));
}

// Smooth spectrum for the rainbow: x 0 violet .. 1 red.
vec3 spectrum(float x) {
	float r = max(1.0 - pow((x - 0.86) / 0.24, 2.0), 0.0) + 0.3 * max(1.0 - pow((x - 0.04) / 0.1, 2.0), 0.0);
	float g = max(1.0 - pow((x - 0.56) / 0.24, 2.0), 0.0);
	float b = max(1.0 - pow((x - 0.22) / 0.22, 2.0), 0.0);
	return vec3(r, g, b);
}

void sky() {
	vec3 d = EYEDIR;
	float y = d.y;
	vec3 col;
	vec3 hdir = normalize(vec3(d.x, 0.0, d.z) + vec3(0.0001, 0.0, 0.0));
	vec3 shdir = normalize(vec3(sun_dir.x, 0.0, sun_dir.z) + vec3(0.0001, 0.0, 0.0));
	float az = dot(hdir, shdir) * 0.5 + 0.5;          // 1 towards the sun's azimuth, 0 away from it
	float sun_down = smoothstep(0.03, -0.06, sun_dir.y);
	if (y >= 0.0) {
		col = mix(horizon_color, top_color, pow(y, 0.55));
		if (glow > 0.001) {
			// --- M18 sky: sunrise / sunset. Sun up: towards the sun the sky runs orange at the horizon -> gold -> pale
			// yellow -> blue (replacing the blue rather than adding to it, so no purple), with a faint warm band all
			// round. Sun down (dusk, dawn): the warm band hugs the horizon around where the sun is, the rest turns deep
			// blue, and opposite it the blue-grey Earth's shadow rises under a pink band (the Belt of Venus).
			float band = exp(-y * mix(4.0, 8.0, sun_down));
			float low = exp(-y * 12.0);
			float anti = (1.0 - az) * (1.0 - az);
			vec3 g0 = mix(vec3(1.3, 0.46, 0.12), vec3(1.1, 0.74, 0.4), smoothstep(0.0, 0.2, y));
			vec3 up_col = mix(col, mix(g0, col, smoothstep(0.08, 0.55, y)), pow(az, 2.2));
			up_col = mix(up_col, vec3(0.9, 0.62, 0.52), band * 0.18 * (1.0 - az));
			vec3 warm = mix(vec3(0.85, 0.52, 0.45), vec3(1.25, 0.5, 0.16), az * az);
			vec3 dn_col = mix(col, warm * 0.8, band * (0.08 + 0.92 * pow(az, 4.5)));
			dn_col += vec3(1.0, 0.58, 0.22) * low * pow(az, 6.0) * 0.45;
			dn_col = mix(dn_col, vec3(0.72, 0.52, 0.65) * (0.35 + 0.65 * day), anti * exp(-abs(y - 0.1) * 16.0) * 0.35);
			dn_col = mix(dn_col, top_color * 1.15, anti * low * 0.6);
			col = mix(col, mix(up_col, dn_col, sun_down), glow);
		}
	}
	else if (AT_CUBEMAP_PASS && bounce > 0.5) {
		// radiance / ambient only (the visible sky below the horizon is unchanged): the lower half
		// stands for sunlit sand, grass and sea around the viewer. Without this ground bounce the
		// shaded sides of trunks, rocks and animals only see a dark navy hemisphere and turn black.
		vec3 gb = vec3(0.27, 0.24, 0.18) * clamp(sun_energy, 0.0, 1.5) * day;
		col = mix(horizon_color, max(gb, ground_color), smoothstep(0.0, 0.3, -y));
	}
	else col = mix(horizon_color, ground_color, clamp(pow(-y, 0.4), 0.0, 1.0));
	float sd = dot(d, sun_dir);
	vec3 sunc = sun_tint * sun_energy;
	// halo & disk
	col += sunc * (pow(max(sd, 0.0), 300.0) * 0.8 + pow(max(sd, 0.0), 12.0) * 0.12) * day;
	col += vec3(1.0, 0.55, 0.25) * pow(max(sd, 0.0), 5.0) * glow * 0.3 * (1.0 - sun_down);   // --- M18 sky: wide warm halo low down
	float disk = smoothstep(0.99955, 0.9997, sd);
	// --- M18 sky: night sky (stars, Milky Way, shooting stars) and the moon, drawn before the clouds cover them
	float md = dot(d, moon_dir);
	vec3 moonc = vec3(0.86, 0.9, 1.0);
	if (y > 0.0 && !AT_CUBEMAP_PASS) {
		if (night > 0.001) {
			vec3 sd3 = star_rot * d;
			float hz = smoothstep(0.0, 0.12, y);          // extinction close to the horizon
			float wash = 1.0 - 0.55 * moon_bright;         // a bright moon washes the faint stars out
			vec3 st = star_layer(sd3, 70.0, 0.9965, 3.0, y) + star_layer(sd3, 190.0, 0.9935, 1.1, y) * wash;
			// Milky Way: a soft band of fixed stars with darker dust lanes
			vec3 mw_n = normalize(vec3(0.3, 0.55, 0.78));
			float b = dot(sd3, mw_n);
			float bandv = exp(-b * b * 26.0);
			if (bandv > 0.05) {
				// 3D noise on the star sphere: no seams, no streaks
				float n = vnoise3(sd3 * 6.0) * 0.5 + vnoise3(sd3 * 13.0 + 7.0) * 0.3 + vnoise3(sd3 * 29.0 + 3.0) * 0.2;
				float dust = smoothstep(0.4, 0.8, vnoise3(sd3 * 9.0 + 11.0)) * exp(-b * b * 120.0);
				float mw = bandv * (0.2 + 0.8 * n * n) * (1.0 - 0.75 * dust);
				col += vec3(0.62, 0.66, 0.8) * mw * 0.045 * night * hz * (1.0 - 0.8 * moon_bright);
				st += star_layer(sd3, 320.0, 0.993, 0.5, y) * bandv * wash;   // the band is full of faint stars
			}
			col += st * night * hz;
			if (meteor_t >= 0.0) {
				vec3 head = normalize(mix(meteor_a, meteor_b, meteor_t));
				vec3 tail = normalize(mix(meteor_a, meteor_b, max(meteor_t - 0.4, 0.0)));
				vec3 ab = head - tail; vec3 ap = d - tail;
				float k = clamp(dot(ap, ab) / max(dot(ab, ab), 1e-9), 0.0, 1.0);
				float dm = length(ap - ab * k);
				float w = pix_angle * 0.7;
				float m = exp(-dm * dm / (w * w)) * k * k * sin(meteor_t * 3.14159);
				col += vec3(0.85, 0.92, 1.0) * m * 2.5 * night * hz;
			}
		}
		if (moon_show > 0.001 && md > 0.995) {
			// the moon: a sphere lit by the sun (the phase follows from where the sun is), darker maria, earthshine
			vec3 mz = moon_dir;
			vec3 mx = normalize(cross(vec3(0.0, 1.0, 0.0), mz));
			vec3 my = cross(mz, mx);
			vec2 uv = vec2(dot(d, mx), dot(d, my)) / MOON_R;
			float r2 = dot(uv, uv);
			if (r2 < 1.0) {
				vec3 n = uv.x * mx + uv.y * my - sqrt(1.0 - r2) * mz;
				float lit = smoothstep(-0.03, 0.09, dot(n, sun_dir));
				float maria = smoothstep(0.42, 0.7, vnoise(uv * 2.3 + 4.0) * 0.6 + vnoise(uv * 5.1 + 9.0) * 0.4);
				float alb = 0.85 - 0.32 * maria - 0.08 * vnoise(uv * 13.0);
				float limb = smoothstep(1.0, 0.86, r2);
				col = mix(col, col * (1.0 - limb * night * 0.9) + moonc * alb * (lit + 0.025 * night) * moon_show * 0.75, limb);
			}
		}
	}
	if (moon_bright > 0.001 && md > 0.0) {
		// moon halo (in the radiance map too: the moon's sheen on the sea)
		float halo = pow(md, 2500.0) * 0.35 + pow(md, 60.0) * 0.045 + pow(md, 8.0) * 0.012;
		if (AT_CUBEMAP_PASS) halo += pow(md, 900.0) * 1.2;
		col += moonc * halo * moon_bright;
	}
	// clouds
	float dens = 0.0;
	if (y > 0.0) {
		vec2 uv = d.xz / (y + 0.12) * 1.4 + cloud_offset;
		float f = fbm(uv);
		float lo = 1.0 - cover - 0.12;
		dens = smoothstep(lo, lo + 0.28, f);
		// self-shadow: sample toward the sun (towards the moon at night)
		vec3 ldir = night > 0.5 ? moon_dir : sun_dir;
		vec2 sdir = normalize(ldir.xz + vec2(0.0001)) * 0.08;
		float f2 = fbm(uv + sdir);
		float shade = clamp(0.55 + (f - f2) * 4.0, 0.25, 1.0);
		// --- M18 sky: the unlit side of a cloud follows the sky's brightness (dark blue-grey at night, not grey)
		vec3 amb = mix(mix(top_color, horizon_color, 0.6) * 1.15, vec3(0.55, 0.6, 0.68) * (0.4 + 0.6 * day), smoothstep(0.0, 0.45, day));
		vec3 ccol = mix(amb, sunc * 0.95 + vec3(0.08), shade * day);
		ccol = mix(ccol, horizon_color, smoothstep(0.25, 0.0, y) * 0.7);
		ccol += sunc * pow(max(sd, 0.0), 8.0) * 0.35 * (1.0 - dens) * day;  // silver lining
		if (glow > 0.001) {
			// --- M18 sky: low sun: cloud bases lit orange / pink from below, strongest towards the sun
			vec3 under = mix(vec3(0.95, 0.45, 0.42), vec3(1.25, 0.6, 0.28), az * az) * mix(1.0, 0.6, sun_down);
			ccol = mix(ccol, under * (0.55 + 0.45 * shade), glow * (0.3 + 0.55 * az) * (1.0 - 0.6 * sun_down * (1.0 - az)));
		}
		if (moon_bright > 0.001) {
			// --- M18 sky: moonlit cloud edges
			ccol += moonc * moon_bright * (0.05 * shade + pow(max(md, 0.0), 10.0) * 0.4 * (1.0 - dens * 0.6)) * night;
		}
		ccol *= 1.0 - 0.35 * smoothstep(0.6, 0.95, cover);   // --- M18 sky: heavy storm clouds are dark
		if (flash > 0.001) {   // --- M18 sky: lightning inside the clouds, brightest towards the bolt
			float near_bolt = pow(max(dot(hdir, flash_dir), 0.0), 2.0);
			ccol += vec3(0.75, 0.8, 1.0) * flash * 1.6 * (0.4 + 0.6 * shade) * (0.3 + 0.7 * near_bolt);
		}
		float fade = smoothstep(0.0, 0.12, y);
		col = mix(col, ccol, dens * fade);
		disk *= 1.0 - dens;
	}
	col += sunc * disk * 18.0 * day * mix(0.15, 1.0, smoothstep(0.02, 0.25, sun_dir.y));   // --- M18 sky: a low sun is not blinding (stays orange)
	if (rainbow > 0.001 && y > -0.01 && !AT_CUBEMAP_PASS) {
		// --- M18 sky: rainbow around the antisolar point: primary 40.5-42.5 deg (red outside), secondary
		// 50-53.5 deg (reversed, fainter), brighter sky inside the primary bow, Alexander's dark band between
		float deg = degrees(acos(clamp(dot(d, -sun_dir), -1.0, 1.0)));
		if (deg < 56.0) {
			float x1 = (deg - 40.4) / 2.2;
			float x2 = (53.4 - deg) / 3.1;
			vec3 bow = spectrum(x1) + 0.4 * spectrum(x2);
			float inside = smoothstep(41.0, 28.0, deg) * 0.07;
			float dark = smoothstep(42.6, 43.6, deg) * smoothstep(50.4, 49.4, deg) * 0.06;
			float vis = rainbow * smoothstep(-0.01, 0.06, y) * (0.6 + 0.4 * dens);
			col *= 1.0 - 0.2 * vis * smoothstep(62.0, 44.0, deg);   // the grey rain curtain the bow stands on
			col = col * (1.0 + (inside - dark) * vis) + bow * 0.36 * vis * (0.4 + 0.6 * day);
		}
	}
	COLOR = col;
}
