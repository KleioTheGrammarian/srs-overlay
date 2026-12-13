"""Zstandard decompression (RFC 8878) in plain Python.

Anki's current deck packages keep their collection zstd-compressed
(collection.anki21b). The standard library reads zstd only from Python 3.14
(compression.zstd), which decompress() uses when it is there. Otherwise this
decoder does the job: decompression only, no dictionaries, slow but fine for
deck-sized files.
"""
from __future__ import annotations

try:
    from compression import zstd as _zstd       # Python 3.14+
except ImportError:
    _zstd = None


class ZstdError(ValueError):
    """Data that isn't zstd, is damaged, or uses a part of the format this doesn't read."""
    pass


def decompress(data: bytes) -> bytes:
    """Unpack zstd data, with Python's own module where there is one (3.14 on) and decompress_py() where there
    isn't."""
    if _zstd is not None:
        return _zstd.decompress(data)
    return decompress_py(data)


MAGIC = 0xFD2FB528

LL_BASE = list(range(16)) + [16, 18, 20, 22, 24, 28, 32, 40, 48, 64, 128, 256, 512, 1024,
                             2048, 4096, 8192, 16384, 32768, 65536]
LL_BITS = [0] * 16 + [1, 1, 1, 1, 2, 2, 3, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]
ML_BASE = [i + 3 for i in range(32)] + [35, 37, 39, 41, 43, 47, 51, 59, 67, 83, 99, 131, 259, 515,
                                        1027, 2051, 4099, 8195, 16387, 32771, 65539]
ML_BITS = [0] * 32 + [1, 1, 1, 1, 2, 2, 3, 3, 4, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]

# Predefined distributions: (accuracy log, normalized counts; -1 = "less than one")
LL_DEFAULT = (6, [4, 3, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 1, 1, 1,
                  2, 2, 2, 2, 2, 2, 2, 2, 2, 3, 2, 1, 1, 1, 1, 1,
                  -1, -1, -1, -1])
ML_DEFAULT = (6, [1, 4, 3, 2, 2, 2, 2, 2, 2, 1, 1, 1, 1, 1, 1, 1,
                  1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
                  1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, -1, -1,
                  -1, -1, -1, -1, -1])
OF_DEFAULT = (5, [1, 1, 1, 1, 1, 1, 2, 2, 2, 1, 1, 1, 1, 1, 1, 1,
                  1, 1, 1, 1, 1, 1, 1, 1, -1, -1, -1, -1, -1])
_DEFAULT_TABLES: dict = {}


# ---------------------------------------------------------------- bit streams
def _start(src: bytes) -> int:
    """Bits in a backward stream: everything below the last byte's top set bit."""
    if not src or not src[-1]:
        raise ZstdError("corrupt bit stream")
    return (len(src) - 1) * 8 + src[-1].bit_length() - 1


def _bits(src: bytes, pos: int, n: int) -> int:
    """n bits ending at bit `pos` of a backward stream (below 0 reads as zeros)."""
    if n == 0:
        return 0
    lo = pos - n
    if lo >= 0:
        return (int.from_bytes(src[lo >> 3:(pos + 7) >> 3], "little") >> (lo & 7)) & ((1 << n) - 1)
    if pos <= 0:
        return 0
    return (int.from_bytes(src[:(pos + 7) >> 3], "little") & ((1 << pos) - 1)) << -lo


# ---------------------------------------------------------------- FSE
def _read_fse_description(data: bytes, start: int, max_symbol: int):
    """Normalized counts of an FSE table. Returns (accuracy log, counts, next byte)."""
    bitpos = start * 8

    def peek(n):
        b0 = bitpos >> 3
        return (int.from_bytes(data[b0:b0 + 8], "little") >> (bitpos & 7)) & ((1 << n) - 1)

    al = peek(4) + 5
    bitpos += 4
    remaining = (1 << al) + 1
    threshold = 1 << al
    nb = al + 1
    counts: list[int] = []
    prev0 = False
    while remaining > 1 and len(counts) <= max_symbol:
        if prev0:
            while True:
                r = peek(2)
                bitpos += 2
                counts.extend([0] * r)
                if r != 3:
                    break
        top = (2 * threshold - 1) - remaining
        v = peek(nb)
        if (v & (threshold - 1)) < top:
            count = v & (threshold - 1)
            bitpos += nb - 1
        else:
            count = v & (2 * threshold - 1)
            if count >= threshold:
                count -= top
            bitpos += nb
        count -= 1
        remaining -= -count if count < 0 else count
        counts.append(count)
        prev0 = count == 0
        while remaining < threshold:
            nb -= 1
            threshold >>= 1
    if remaining != 1 or len(counts) > max_symbol + 1:
        raise ZstdError("corrupt FSE table")
    return al, counts, (bitpos + 7) >> 3


def _build_fse(al: int, counts: list[int]):
    """Decoding table: (accuracy log, symbols, bits to read, baselines)."""
    size = 1 << al
    sym = [0] * size
    high = size - 1
    nxt = [0] * len(counts)
    for s, c in enumerate(counts):
        if c == -1:
            sym[high] = s
            high -= 1
            nxt[s] = 1
        else:
            nxt[s] = c
    pos, step, mask = 0, (size >> 1) + (size >> 3) + 3, size - 1
    for s, c in enumerate(counts):
        for _ in range(c if c > 0 else 0):
            sym[pos] = s
            pos = (pos + step) & mask
            while pos > high:
                pos = (pos + step) & mask
    nbits, base = [0] * size, [0] * size
    for i in range(size):
        s = sym[i]
        ns = nxt[s]
        nxt[s] += 1
        nb = al - (ns.bit_length() - 1)
        nbits[i] = nb
        base[i] = (ns << nb) - size
    return al, sym, nbits, base


def _default_table(key: str):
    if key not in _DEFAULT_TABLES:
        _DEFAULT_TABLES[key] = _build_fse(*{"ll": LL_DEFAULT, "of": OF_DEFAULT, "ml": ML_DEFAULT}[key])
    return _DEFAULT_TABLES[key]


# ---------------------------------------------------------------- Huffman
def _read_huffman(data: bytes, p: int):
    """Huffman tree description. Returns ((max bits, symbols, lengths), next byte)."""
    hb = data[p]
    p += 1
    if hb >= 128:
        n = hb - 127
        weights = [(data[p + i // 2] >> 4) if i % 2 == 0 else (data[p + i // 2] & 15) for i in range(n)]
        p += (n + 1) // 2
    else:
        end = p + hb
        al, counts, q = _read_fse_description(data, p, 255)
        if al > 6:
            raise ZstdError("corrupt Huffman weights")
        _, sym, nbits, base = _build_fse(al, counts)
        src = data[q:end]
        pos = _start(src)
        s1 = _bits(src, pos, al)
        pos -= al
        s2 = _bits(src, pos, al)
        pos -= al
        weights = []
        while True:
            weights.append(sym[s1])
            n = nbits[s1]
            s1 = base[s1] + _bits(src, pos, n)
            pos -= n
            if pos < 0:
                weights.append(sym[s2])
                break
            weights.append(sym[s2])
            n = nbits[s2]
            s2 = base[s2] + _bits(src, pos, n)
            pos -= n
            if pos < 0:
                weights.append(sym[s1])
                break
            if len(weights) > 255:
                raise ZstdError("corrupt Huffman weights")
        p = end
    total = sum(1 << (w - 1) for w in weights if w)
    if not total:
        raise ZstdError("corrupt Huffman weights")
    max_bits = total.bit_length()
    rest = (1 << max_bits) - total
    if rest & (rest - 1) or max_bits > 11:
        raise ZstdError("corrupt Huffman weights")
    weights.append(rest.bit_length())
    size = 1 << max_bits
    hsym, hlen = bytearray(size), bytearray(size)
    at = 0
    for w in range(1, max_bits + 1):
        span, length = 1 << (w - 1), max_bits + 1 - w
        for s, x in enumerate(weights):
            if x == w:
                hsym[at:at + span] = bytes((s,)) * span
                hlen[at:at + span] = bytes((length,)) * span
                at += span
    return (max_bits, bytes(hsym), bytes(hlen)), p


def _huffman_stream(src: bytes, count: int, table) -> bytes:
    max_bits, hsym, hlen = table
    out = bytearray(count)
    pos = _start(src)
    mask = (1 << max_bits) - 1
    frombytes = int.from_bytes
    for i in range(count):
        lo = pos - max_bits
        if lo >= 0:
            v = (frombytes(src[lo >> 3:(pos + 7) >> 3], "little") >> (lo & 7)) & mask
        elif pos > 0:
            v = ((frombytes(src[:(pos + 7) >> 3], "little") & ((1 << pos) - 1)) << -lo) & mask
        else:
            v = 0
        out[i] = hsym[v]
        pos -= hlen[v]
    return bytes(out)


# ---------------------------------------------------------------- blocks
def _literals(b: bytes, st: dict):
    b0 = b[0]
    ltype, sf = b0 & 3, (b0 >> 2) & 3
    if ltype in (0, 1):                                     # raw or RLE
        if sf in (0, 2):
            regen, p = b0 >> 3, 1
        elif sf == 1:
            regen, p = (b0 >> 4) + (b[1] << 4), 2
        else:
            regen, p = (b0 >> 4) + (b[1] << 4) + (b[2] << 12), 3
        if ltype == 0:
            return b[p:p + regen], p + regen
        return bytes((b[p],)) * regen, p + 1
    streams, hsize, nbits = {0: (1, 3, 10), 1: (4, 3, 10), 2: (4, 4, 14), 3: (4, 5, 18)}[sf]
    h = int.from_bytes(b[:hsize], "little")
    mask = (1 << nbits) - 1
    regen, csize = (h >> 4) & mask, (h >> (4 + nbits)) & mask
    p, end = hsize, hsize + csize
    if ltype == 2:
        st["huf"], p = _read_huffman(b, p)
    elif st["huf"] is None:
        raise ZstdError("missing Huffman table")
    if streams == 1:
        return _huffman_stream(b[p:end], regen, st["huf"]), end
    sizes = [int.from_bytes(b[p + 2 * i:p + 2 * i + 2], "little") for i in range(3)]
    p += 6
    sizes.append(end - p - sum(sizes))
    each = (regen + 3) // 4
    parts = []
    for i, size in enumerate(sizes):
        parts.append(_huffman_stream(b[p:p + size], each if i < 3 else regen - 3 * each, st["huf"]))
        p += size
    return b"".join(parts), end


def _compressed_block(b: bytes, out: bytearray, st: dict) -> None:
    lit, p = _literals(b, st)
    n0 = b[p]
    if n0 < 128:
        nseq, p = n0, p + 1
    elif n0 < 255:
        nseq, p = ((n0 - 128) << 8) + b[p + 1], p + 2
    else:
        nseq, p = b[p + 1] + (b[p + 2] << 8) + 0x7F00, p + 3
    if nseq == 0:
        out += lit
        return
    modes = b[p]
    p += 1
    for key, shift, max_symbol in (("ll", 6, 35), ("of", 4, 31), ("ml", 2, 52)):
        mode = (modes >> shift) & 3
        if mode == 0:
            st[key] = _default_table(key)
        elif mode == 1:
            st[key] = (0, [b[p]], [0], [0])
            p += 1
        elif mode == 2:
            al, counts, p = _read_fse_description(b, p, max_symbol)
            st[key] = _build_fse(al, counts)
        elif st[key] is None:
            raise ZstdError("missing FSE table")
    ll_al, ll_sym, ll_nb, ll_base = st["ll"]
    of_al, of_sym, of_nb, of_base = st["of"]
    ml_al, ml_sym, ml_nb, ml_base = st["ml"]
    src = b[p:]
    pos = _start(src)
    bits = _bits
    ll = bits(src, pos, ll_al)
    pos -= ll_al
    of = bits(src, pos, of_al)
    pos -= of_al
    ml = bits(src, pos, ml_al)
    pos -= ml_al
    rep = st["rep"]
    lp = 0
    for i in range(nseq):
        ofc, llc, mlc = of_sym[of], ll_sym[ll], ml_sym[ml]
        ofv = (1 << ofc) + bits(src, pos, ofc)
        pos -= ofc
        n = ML_BITS[mlc]
        mlv = ML_BASE[mlc] + bits(src, pos, n)
        pos -= n
        n = LL_BITS[llc]
        llv = LL_BASE[llc] + bits(src, pos, n)
        pos -= n
        if i != nseq - 1:
            n = ll_nb[ll]
            ll = ll_base[ll] + bits(src, pos, n)
            pos -= n
            n = ml_nb[ml]
            ml = ml_base[ml] + bits(src, pos, n)
            pos -= n
            n = of_nb[of]
            of = of_base[of] + bits(src, pos, n)
            pos -= n
        if llv:
            out += lit[lp:lp + llv]
            lp += llv
        if ofv > 3:
            off = ofv - 3
            rep = [off, rep[0], rep[1]]
        else:
            idx = ofv if llv == 0 else ofv - 1
            if idx == 0:
                off = rep[0]
            elif idx == 1:
                off = rep[1]
                rep = [rep[1], rep[0], rep[2]]
            elif idx == 2:
                off = rep[2]
                rep = [rep[2], rep[0], rep[1]]
            else:
                off = rep[0] - 1
                rep = [off, rep[0], rep[1]]
        start = len(out) - off
        if off <= 0 or start < 0:
            raise ZstdError("corrupt match offset")
        if off >= mlv:
            out += out[start:start + mlv]
        else:
            pattern = out[start:]
            out += (pattern * (mlv // off + 1))[:mlv]
    out += lit[lp:]
    st["rep"] = rep


def decompress_py(data: bytes) -> bytes:
    """Unpack zstd data in plain Python, which is slow but needs nothing installed. Checksums are skipped, not
    checked."""
    data = bytes(data)
    result = bytearray()
    p = 0
    while p < len(data):
        magic = int.from_bytes(data[p:p + 4], "little")
        if 0x184D2A50 <= magic <= 0x184D2A5F:                  # skippable frame
            p += 8 + int.from_bytes(data[p + 4:p + 8], "little")
            continue
        if magic != MAGIC:
            raise ZstdError("not zstd data")
        fhd = data[p + 4]
        p += 5
        if fhd & 0x08:
            raise ZstdError("corrupt frame header")
        single, checksum, did_flag, fcs_flag = (fhd >> 5) & 1, (fhd >> 2) & 1, fhd & 3, fhd >> 6
        if not single:
            p += 1                                              # window descriptor
        did_size = (0, 1, 2, 4)[did_flag]
        if int.from_bytes(data[p:p + did_size], "little"):
            raise ZstdError("zstd dictionaries aren't supported")
        p += did_size + (1 if single else 0, 2, 4, 8)[fcs_flag]
        out = bytearray()
        st = {"ll": None, "of": None, "ml": None, "huf": None, "rep": [1, 4, 8]}
        while True:
            if p + 3 > len(data):
                raise ZstdError("truncated zstd data")
            bh = int.from_bytes(data[p:p + 3], "little")
            p += 3
            last, btype, bsize = bh & 1, (bh >> 1) & 3, bh >> 3
            if btype == 0:
                out += data[p:p + bsize]
                p += bsize
            elif btype == 1:
                out += bytes((data[p],)) * bsize
                p += 1
            elif btype == 2:
                _compressed_block(data[p:p + bsize], out, st)
                p += bsize
            else:
                raise ZstdError("corrupt block")
            if last:
                break
        if checksum:
            p += 4
        result += out
    return bytes(result)
