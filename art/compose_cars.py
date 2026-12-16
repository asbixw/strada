"""Compose full playable STR1 packets for Viaggio chassis and the SVJ.

3.car-5.car combine the authored Viaggio shells with the matching Verona
calipers and forged wheel packets (their headers and hub coordinates are
identical). 6.car / 6-lite.car wrap the procedural SVJ shell.
Run after art/svj.py:
    python3 art/compose_cars.py
"""
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / 'public' / 'models'

def read_packet(buf, off):
    n, i = struct.unpack_from('<II', buf, off); off += 8
    verts = [struct.unpack_from('<8h', buf, off + 16 * k) for k in range(n)]
    off += 16 * n
    idx = list(struct.unpack_from('<%dI' % i, buf, off)); off += 4 * i
    return verts, idx, off

def pack_packet(verts, idx):
    out = bytearray(struct.pack('<II', len(verts), len(idx)))
    for v in verts: out += struct.pack('<8h', *v)
    out += struct.pack('<%dI' % len(idx), *idx)
    return bytes(out)

def calipers(verts, idx, header):
    n = len(verts)
    offset, radius, frontRadius, rear, front, tail = header
    cuts = [n]; first = n; part = 3
    while first > 0:
        i = first - 1; m = verts[i][6]
        if m not in (11, 15, 16, 17): break
        x, y, z = verts[i][0] / 12000, verts[i][1] / 12000, verts[i][2] / 12000
        yy = y - (frontRadius if z < 0 else radius)
        dz = z - (front if z < 0 else rear)
        if abs(abs(x) - offset) > .116 or yy * yy + dz * dz > .0635: break
        wheel = (2 if z < 0 else 0) + (1 if x > 0 else 0)
        if wheel != part:
            if wheel != part - 1: raise RuntimeError('caliper wheel order')
            cuts.insert(0, first); part = wheel
        first -= 1
    if part != 0 or first == 0: raise RuntimeError('calipers not found cleanly')
    cuts.insert(0, first)
    split = len(idx)
    while split and idx[split - 1] >= first: split -= 1
    if split == 0 or split % 3: raise RuntimeError('caliper index split')
    return verts[first:], [v - first for v in idx[split:]], cuts

def read_full(id):
    buf = (MODELS / f'{id}.car').read_bytes()
    header = struct.unpack_from('<6f', buf, 4)
    assert buf[:4] == b'STR1'
    sv, si, off = read_packet(buf, 28)
    wheel_bytes = buf[off:]
    return buf[:28], header, sv, si, wheel_bytes

def read_lite(id):
    buf = (MODELS / f'{id}-lite.car').read_bytes()
    assert buf[:4] == b'STR1'
    sv, si, off = read_packet(buf, 28)
    wv, wi, end = read_packet(buf, off)
    assert end == len(buf)
    return buf[:28], sv, si, pack_packet(wv, wi)

def compose_traffic(i, donor):
    hdr, _, dv, di, wheel_bytes = read_full(donor)
    lhdr, lsv, lsi, lwheel = read_lite(i)
    assert hdr == lhdr
    header = struct.unpack_from('<6f', hdr, 4)
    cv, ci, cuts = calipers(dv, di, header)
    base = len(lsv)
    sv = lsv + cv
    si = lsi + [base + x for x in ci]
    shell = pack_packet(sv, si)
    full = hdr + shell + wheel_bytes
    (MODELS / f'{i}.car').write_bytes(full)
    print(f'{i}.car', len(full), 'bytes; caliper start', cuts[0], 'cuts', cuts)

def compose_svj():
    hdr, header, dv, di, wheel_bytes = read_full(0)
    cv, ci, cuts = calipers(dv, di, header)
    shell_packet = (ROOT / 'temp' / 'svj_shell.packet').read_bytes()
    sv, si, off = read_packet(shell_packet, 0)
    assert off == len(shell_packet)
    base = len(sv)
    fv = sv + cv
    fi = si + [base + x for x in ci]
    shell_full = pack_packet(fv, fi)
    (MODELS / '6.car').write_bytes(hdr + shell_full + wheel_bytes)
    (MODELS / '6-lite.car').write_bytes(hdr + pack_packet(sv, si) + wheel_bytes)
    print('6.car', 28 + len(shell_full) + len(wheel_bytes), 'bytes; calipers', cuts)

if __name__ == '__main__':
    compose_traffic(3, 0)
    compose_traffic(4, 1)
    compose_traffic(5, 2)
    compose_svj()
