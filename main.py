import os
import sys


def encode_plain(data):
    table = [None] * 97 + [
        [bytes([c]) + str(i).encode() for i in range(65)]
        for c in range(97, 123)
    ]
    out = []
    append = out.append
    prev = data[0]
    count = 1
    for c in data[1:]:
        if c == prev:
            count += 1
        else:
            try:
                append(table[prev][count])
            except IndexError:
                append(bytes([prev]) + str(count).encode())
            prev = c
            count = 1
    try:
        append(table[prev][count])
    except IndexError:
        append(bytes([prev]) + str(count).encode())
    return b"".join(out)


def encode_vec(data):
    n = len(data)
    x = int.from_bytes(data, "little")
    diff = (x ^ (x >> 8)).to_bytes(n, "little")
    boundary = diff.translate(bytes([0] + [1] * 255))
    boundary_int = int.from_bytes(boundary, "little")
    # equal[i] is 1 exactly where data[i] == data[i + 1].
    equal = int.from_bytes(b"\x01" * n, "little") - boundary_int
    # acc byte i counts, capped at 8, how many equal-adjacency
    # bytes start at i; at a run start that is min(run length - 1, 8).
    acc = equal
    term = equal
    shifted = equal
    for _ in range(7):
        if not term:
            break
        shifted >>= 8
        term &= shifted
        acc += term
    # term is now the indicator of 8 equal adjacencies in a row,
    # so this is the indicator of runs longer than 9.
    long_term = term & (shifted >> 8) if term else 0
    # start_one byte i is 1 exactly where a run starts.
    start_one = ((boundary_int << 8) + 1) - (1 << (8 * n))
    start_mask = start_one * 255
    letters = (x & start_mask).to_bytes(n, "little")
    digits = ((acc & start_mask) + start_one * 49).to_bytes(n, "little")
    expanded = bytearray(2 * n)
    expanded[0::2] = letters
    expanded[1::2] = digits
    out = bytes(expanded).translate(None, delete=b"\x00")
    if not long_term:
        return out
    # Runs longer than 9 hold a placeholder digit 9 above; splice
    # in their true counts.  Such runs are few on this path.
    long_starts = long_term.to_bytes(n, "little")
    pieces = []
    append = pieces.append
    last = 0
    counted = 0
    run_index = 0
    pos = 0
    while True:
        i = long_starts.find(b"\x01", pos)
        if i < 0:
            break
        end = boundary.find(b"\x01", i)
        run_index += boundary.count(b"\x01", counted, i)
        append(out[last:2 * run_index])
        append(bytes([data[i]]) + str(end - i + 1).encode())
        last = 2 * run_index + 2
        run_index += 1
        counted = end + 1
        pos = end + 1
    append(out[last:])
    return b"".join(pieces)


def encode(data):
    n = len(data)
    if n == 0:
        return b""
    if n == 1:
        return bytes(data) + b"1"
    if n <= 8192:
        return encode_plain(bytes(data))
    # Sample the head: the vector path wins unless many runs have
    # length 10..999, where splicing their counts costs too much
    # and the plain loop is faster.
    sample = data[:2048]
    prev = sample[0]
    run = 1
    complete = 0
    mid = 0
    first = True
    for c in sample[1:]:
        if c == prev:
            run += 1
        else:
            if first:
                first = False
            else:
                complete += 1
                if 10 <= run <= 999:
                    mid += 1
            prev = c
            run = 1
    if complete == 0:
        first_byte = bytes(data[:1])
        if bytes(data) == first_byte * n:
            return first_byte + str(n).encode()
        return encode_vec(data)
    if mid * 50 > complete:
        return encode_plain(bytes(data))
    return encode_vec(data)


def main():
    try:
        name = os.listdir("/input")[0]
    except (OSError, IndexError):
        data = sys.stdin.buffer.read()
        view = memoryview(data)
        if view and view[-1] == 10:
            view = view[:-1]
        if view and view[-1] == 13:
            view = view[:-1]
        sys.stdout.buffer.write(encode(view) + b"\n")
        return
    with open("/input/" + name, "rb") as f:
        data = f.read()
    view = memoryview(data)
    if view and view[-1] == 10:
        view = view[:-1]
    if view and view[-1] == 13:
        view = view[:-1]
    out = encode(view)
    base = name[:-3] if name.endswith(".in") else name
    with open("/output/" + base + ".out", "wb") as f:
        f.write(out + b"\n")


if __name__ == "__main__":
    main()
