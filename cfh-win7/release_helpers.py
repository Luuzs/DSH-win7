"""Checksum and Electron ASAR helpers for the pinned CFH release."""
import hashlib
import json
import shutil
import struct

binary_files = ("DeepSeek Harness.exe", "resources/app.asar")

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verify(path, expected):
    if digest(path) != expected:
        raise ValueError("Checksum mismatch: " + str(path))


def once(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise ValueError("Release layout mismatch: " + anchor)
    return text.replace(anchor, replacement)


def patch_member(folder, member, transform):
    archive = folder / binary_files[1]
    with archive.open("rb") as f:
        _, size, _, n = struct.unpack("<4I", f.read(16))
        raw = f.read(n)
        head = json.loads(raw)
        item = head
        for part in member.split("/"):
            item = item["files"][part]
        pos, old_length = int(item["offset"]), item["size"]
        start = 8 + size
        f.seek(start + pos)
        js = f.read(old_length).decode()
    new_js = transform(js)
    data = new_js.encode()
    item["size"] = len(data)
    digest = item["integrity"]
    digest["hash"] = hashlib.sha256(data).hexdigest()
    block = digest["blockSize"]
    digest["blocks"] = [hashlib.sha256(data[i:i+block]).hexdigest() for i in range(0,len(data),block)]
    def shift(tree):
        for r in tree.values():
            if "files" in r:
                shift(r["files"])
            elif "offset" in r and int(r["offset"]) > pos:
                r["offset"] = str(int(r["offset"]) + len(data) - old_length)
    shift(head["files"])
    updated = json.dumps(head,ensure_ascii=False,separators=(",",":")).encode()
    pad = (-len(updated)) % 4
    tmp = archive.with_suffix(".new")
    with archive.open("rb") as f, tmp.open("wb") as w:
        w.write(struct.pack("<4I",4,len(updated)+8+pad,len(updated)+4+pad,len(updated)))
        w.write(updated + b"\0"*pad)
        f.seek(start)
        left = pos
        while left:
            buf = f.read(min(left, 1024**2))
            w.write(buf)
            left -= len(buf)
        w.write(data)
        f.seek(old_length,1)
        shutil.copyfileobj(f,w)
    tmp.replace(archive)
    exe = folder / binary_files[0]
    blob = exe.read_bytes()
    old_hash = hashlib.sha256(raw).hexdigest().encode()
    if blob.count(old_hash) != 1:
        raise ValueError("Unknown Electron ASAR binding")
    exe.write_bytes(blob.replace(old_hash,hashlib.sha256(updated).hexdigest().encode()))
    return new_js
