"""Fastest run-length encoder.

Reads the only <id>.in file in MAKEFUN_INPUT_DIR (fallback /input),
a line of lowercase letters, and writes its run-length encoding
(letter + decimal count per maximal run) to <id>.out in
MAKEFUN_OUTPUT_DIR (fallback /output).

Three strategies, chosen by sampling the fraction of equal adjacent
byte pairs (a cheap proxy for run structure) at the start, middle and
end of the input:

* Almost no equal adjacents (mostly length-1 runs): locate the rare
  longer runs with a regex and build the length-1 stretches by
  interleaving the raw bytes with b"1" via slice assignment, which
  runs entirely in C.
* Almost all equal adjacents (very long runs): extract every run with
  one regex findall and map each run through a precomputed encoding
  cache with dict.__getitem__, again a C loop.
* Everything else: a tight Python loop over the bytes, flushing each
  run through a precomputed per-letter encoding table.

Benchmarks on 900k inputs (this machine): alternating letters ~19ms
(interleave) vs ~40ms (loop); random letters ~40ms (loop); length-2
runs ~28ms (loop); length-64 runs ~4ms (findall) vs ~15ms (loop);
single 900k run <1ms (findall).  `re` is imported lazily so the loop
path does not pay its import cost.
"""

import os


def _encode_interleave(data):
    """Mostly length-1 runs: interleave singles, regex for the rest."""
    import re

    cache = {}
    for c in range(97, 123):
        ch = bytes([c])
        for length in range(1, 33):
            cache[ch * length] = ch + str(length).encode()
    get = cache.get
    out = []
    pos = 0
    for m in re.finditer(rb"(.)\1+", data):
        s = data[pos:m.start()]
        if s:
            seg = bytearray(b" 1" * len(s))
            seg[0::2] = s
            out.append(seg)
        g = m.group(0)
        enc = get(g)
        out.append(enc if enc is not None else g[:1] + str(len(g)).encode())
        pos = m.end()
    s = data[pos:]
    if s:
        seg = bytearray(b" 1" * len(s))
        seg[0::2] = s
        out.append(seg)
    return b"".join(out)


def _encode_findall(data):
    """Very long runs: C regex extracts runs, C dict map encodes them."""
    import re

    cache = {}
    for c in range(97, 123):
        ch = bytes([c])
        for length in range(1, 33):
            cache[ch * length] = ch + str(length).encode()
    runs = re.findall(
        rb"a+|b+|c+|d+|e+|f+|g+|h+|i+|j+|k+|l+|m+|"
        rb"n+|o+|p+|q+|r+|s+|t+|u+|v+|w+|x+|y+|z+",
        data,
    )
    try:
        return b"".join(map(cache.__getitem__, runs))
    except KeyError:
        # Some run longer than the cache: fill in the distinct ones.
        for r in set(runs):
            if r not in cache:
                cache[r] = r[:1] + str(len(r)).encode()
        return b"".join(map(cache.__getitem__, runs))


def _encode_loop(data):
    """General case: tight byte loop with precomputed encodings."""
    enc = [None] * 97 + [
        [b""] + [bytes([c]) + str(length).encode() for length in range(1, 65)]
        for c in range(97, 123)
    ] + [None] * 133
    out = bytearray()
    extend = out.extend
    # Iterate without slicing (data[1:] would copy the whole input),
    # and let the table lookup raise for counts past the table instead
    # of paying a comparison + conditional on every run: try/except
    # setup is free when no exception occurs, so the common flush is
    # a single subscript.  Measured ~13% faster on random/aabb/spec
    # 900k inputs than the cnt<65 conditional form.
    it = iter(data)
    prev = next(it)
    cnt = 1
    for c in it:
        if c == prev:
            cnt += 1
        else:
            try:
                extend(enc[prev][cnt])
            except IndexError:
                extend(bytes([prev]) + str(cnt).encode())
            prev = c
            cnt = 1
    try:
        extend(enc[prev][cnt])
    except IndexError:
        extend(bytes([prev]) + str(cnt).encode())
    return bytes(out)


def encode(data):
    n = len(data)
    if n == 0:
        return b""
    if n >= 8192:
        from operator import eq

        equal = 0
        pairs = 0
        for start in (0, n // 2 - 1024, n - 2048):
            chunk = data[start:start + 2048]
            equal += sum(map(eq, chunk, chunk[1:]))
            pairs += len(chunk) - 1
        frac = equal / pairs
        if frac < 0.022:
            return _encode_interleave(data)
        if frac > 0.91:
            return _encode_findall(data)
    return _encode_loop(data)


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    names = os.listdir(in_dir)
    inputs = [name for name in names if name.endswith(".in")] or names
    name = inputs[0]
    with open(os.path.join(in_dir, name), "rb") as f:
        data = f.read()
    if data.endswith(b"\n"):
        data = data[:-1]
        if data.endswith(b"\r"):
            data = data[:-1]
    stem = name[:-3] if name.endswith(".in") else name
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, stem + ".out"), "wb") as f:
        f.write(encode(data))
        f.write(b"\n")


if __name__ == "__main__":
    main()
