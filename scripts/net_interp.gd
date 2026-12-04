extends RefCounted
## --- M17 net: playout clock for smooth remote motion (snapshot interpolation).
## Remote motion (creatures from the server, other players from their owners) arrives as timestamped samples at
## 10-15 Hz with network jitter. Each stream gets one of these clocks: it maps the sender's timestamps to local
## time and shows the motion `delay` seconds in the past, so the render time almost always falls between two
## received samples (interpolation) and only briefly past the newest one (extrapolation, at most MAX_EXTRAP).
## The offset follows the least delayed packets (a faster packet pulls it forward quickly, slower ones only
## drift it back slowly), so jitter does not shake the clock; a jump of more than a second (the night skip,
## a reconnect) resets it. No class_name on purpose: preload it (new global classes need an editor import).

const MAX_EXTRAP := 0.3        # seconds a stream may run past its newest sample before it holds still

var delay := 0.12
var off := 0.0                 # sender time - local time, for the least delayed packets
var ok := false

func _init(d := 0.12) -> void:
	delay = d

static func local_s() -> float:
	return Time.get_ticks_usec() / 1000000.0

## A sample stamped `t` (sender's clock) has just arrived.
func sample(t: float) -> void:
	var o := t - local_s()
	if not ok or absf(o - off) > 1.0:
		off = o; ok = true
	elif o > off:
		off = lerpf(off, o, 0.5)     # less delayed than before: catch up
	else:
		off = lerpf(off, o, 0.01)    # more delayed: drift back over ~100 packets

## The sender-clock time to show now.
func render_time() -> float:
	return local_s() + off - delay

## Index i of the newest sample at or before `rt` in a time-sorted buffer of [t, ...] entries, after dropping the
## ones that are no longer needed (keeps that sample and everything after it). -1 if every sample is newer.
static func trim(buf: Array, rt: float) -> int:
	while buf.size() > 2 and float(buf[1][0]) <= rt:
		buf.pop_front()
	if buf.is_empty() or float(buf[0][0]) > rt: return -1
	return 0

## Blend factor between samples a (time ta) and b (time tb) at `rt`: 0..1 inside, above 1 = extrapolation, capped.
static func blend(ta: float, tb: float, rt: float) -> float:
	var span := maxf(tb - ta, 0.001)
	return clampf((rt - ta) / span, 0.0, 1.0 + MAX_EXTRAP / span)
