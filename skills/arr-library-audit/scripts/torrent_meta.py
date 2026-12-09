"""Read .torrent metadata (bencode) without a torrent library. Standard library only."""
import hashlib


def decode(buf):
    pos = 0

    def read():
        nonlocal pos
        c = buf[pos:pos + 1]
        if c == b'i':
            end = buf.index(b'e', pos)
            n = int(buf[pos + 1:end])
            pos = end + 1
            return n
        if c in (b'l', b'd'):
            pos += 1
            v = [] if c == b'l' else {}
            while buf[pos:pos + 1] != b'e':
                if c == b'l':
                    v.append(read())
                else:
                    k = read()
                    v[k] = read()
            pos += 1
            return v
        end = buf.index(b':', pos)
        n = int(buf[pos:end])
        pos = end + 1
        s = buf[pos:pos + n]
        pos += n
        return s
    return read()


def encode(x):
    if isinstance(x, int):
        return b'i' + str(x).encode() + b'e'
    if isinstance(x, bytes):
        return str(len(x)).encode() + b':' + x
    if isinstance(x, list):
        return b'l' + b''.join(encode(i) for i in x) + b'e'
    return b'd' + b''.join(encode(k) + encode(x[k]) for k in sorted(x)) + b'e'


def files(raw):
    """Return (name, infohash, [(relative path, length), ...]) for a .torrent's bytes."""
    info = decode(raw)[b'info']
    name = info[b'name'].decode('utf-8', 'replace')
    ih = hashlib.sha1(encode(info)).hexdigest()
    if b'files' in info:
        fl = [('/'.join(p.decode('utf-8', 'replace') for p in f[b'path']), f[b'length']) for f in info[b'files']]
    else:
        fl = [(name, info[b'length'])]
    return name, ih, fl
