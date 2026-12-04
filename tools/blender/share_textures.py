"""Move embedded glb images into one shared folder (assets/models/tex/), deduplicated by content.

Each .glb then references its images by relative URI ("tex/<name>_<hash>.jpg"), so Godot imports
every distinct texture once instead of once per model (halves download size and video memory).
Idempotent: glbs without embedded images are left untouched.
usage: python3 tools/blender/share_textures.py [models_dir]
"""
import hashlib, json, os, struct, sys

def read_glb(path):
    data = open(path, "rb").read()
    magic, ver, length = struct.unpack("<III", data[:12])
    assert magic == 0x46546C67, path
    off = 12; js = None; bin_ = b""
    while off < length:
        clen, ctype = struct.unpack("<II", data[off:off + 8])
        chunk = data[off + 8:off + 8 + clen]
        if ctype == 0x4E4F534A: js = json.loads(chunk)
        elif ctype == 0x004E4942: bin_ = chunk
        off += 8 + clen
    return js, bin_

def write_glb(path, js, bin_):
    jb = json.dumps(js, separators=(",", ":")).encode()
    jb += b" " * ((4 - len(jb) % 4) % 4)
    bin_ += b"\0" * ((4 - len(bin_) % 4) % 4)
    chunks = struct.pack("<II", len(jb), 0x4E4F534A) + jb
    if bin_: chunks += struct.pack("<II", len(bin_), 0x004E4942) + bin_
    open(path, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + len(chunks)) + chunks)

def process(path, tex_dir):
    js, bin_ = read_glb(path)
    imgs = js.get("images", [])
    if not any("bufferView" in im for im in imgs): return 0
    bvs = js["bufferViews"]
    image_bvs = set()
    for im in imgs:
        if "bufferView" not in im: continue
        bv = bvs[im["bufferView"]]
        raw = bin_[bv.get("byteOffset", 0):bv.get("byteOffset", 0) + bv["byteLength"]]
        ext = ".png" if im.get("mimeType") == "image/png" else ".jpg"
        name = "".join(c if c.isalnum() or c in "_-" else "_" for c in im.get("name", "img"))
        fn = "%s_%s%s" % (name, hashlib.md5(raw).hexdigest()[:8], ext)
        dst = os.path.join(tex_dir, fn)
        if not os.path.exists(dst): open(dst, "wb").write(raw)
        image_bvs.add(im["bufferView"])
        del im["bufferView"]
        im["uri"] = "tex/" + fn
    # compact the binary buffer: keep only the views that are still referenced
    remap = {}; new_bin = bytearray(); new_bvs = []
    for i, bv in enumerate(bvs):
        if i in image_bvs: continue
        start = bv.get("byteOffset", 0)
        while len(new_bin) % 4: new_bin.append(0)
        nb = dict(bv); nb["byteOffset"] = len(new_bin); nb["buffer"] = 0
        new_bin += bin_[start:start + bv["byteLength"]]
        remap[i] = len(new_bvs); new_bvs.append(nb)
    js["bufferViews"] = new_bvs
    for acc in js.get("accessors", []):
        if "bufferView" in acc: acc["bufferView"] = remap[acc["bufferView"]]
        sp = acc.get("sparse")
        if sp:
            sp["indices"]["bufferView"] = remap[sp["indices"]["bufferView"]]
            sp["values"]["bufferView"] = remap[sp["values"]["bufferView"]]
    js["buffers"] = [{"byteLength": len(new_bin)}]
    write_glb(path, js, bytes(new_bin))
    return len(image_bvs)

if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv) > 1 else "assets/models"
    tex = os.path.join(d, "tex"); os.makedirs(tex, exist_ok=True)
    # several builders may finish at the same time: serialize the whole pass
    lock = open(os.path.join(tex, ".share.lock"), "w")
    try:
        import fcntl                       # Linux / macOS
        fcntl.flock(lock, fcntl.LOCK_EX)
    except ImportError:                    # Windows: lock the first byte (retries for ~10 s, then raises)
        import msvcrt, time
        for _ in range(60):
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1); break
            except OSError:
                time.sleep(1)
    n = 0; files = 0; used = set()
    for f in sorted(os.listdir(d)):
        if f.endswith(".glb"):
            k = process(os.path.join(d, f), tex)
            n += k; files += k > 0
            js, _ = read_glb(os.path.join(d, f))
            used.update(im["uri"][4:] for im in js.get("images", []) if im.get("uri", "").startswith("tex/"))
    # drop textures no model references any more (and their Godot import files)
    pruned = 0
    for f in os.listdir(tex):
        if f.endswith(".import") or f.startswith("."): continue
        if f not in used:
            os.remove(os.path.join(tex, f)); pruned += 1
            if os.path.exists(os.path.join(tex, f + ".import")): os.remove(os.path.join(tex, f + ".import"))
    print("shared textures: %d images moved out of %d glbs; %d textures in use, %d unused removed" % (n, files, len(used), pruned))
