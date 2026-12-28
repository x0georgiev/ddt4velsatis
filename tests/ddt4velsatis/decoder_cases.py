"""Made-up replies for every readable value in a definition file, the same on every run."""
import hashlib
import random


def cases(name, definition):
    """Yield (request name, value name, reply). Works on the raw JSON, so any decoder can be tested."""
    data = definition["data"]
    requests = {r["name"]: r for r in definition["requests"]}  # the last of two equal names counts
    for request in requests.values():
        items = {k: v for k, v in request.get("receivebyte_dataitems", {}).items() if k in data}
        if not items:
            continue
        size = max(i.get("firstbyte", 0) + (data[k].get("bitscount", 8) + i.get("bitoffset", 0) + 7) // 8 - 1
                   for k, i in items.items())
        rng = random.Random("%s|%s" % (name, request["name"]))
        replies = [bytes(rng.getrandbits(8) for _ in range(size)) for _ in range(4)]
        replies += [b"\x00" * size, b"\xff" * size, replies[0][:size // 2]]
        for reply in replies:
            for value in items:
                yield request["name"], value, reply.hex().upper()


def fingerprint(name, definition, decode):
    """Count the values and hash them all. decode(request, value, reply) -> (display text, hex text)"""
    digest, count = hashlib.sha256(), 0
    for request, value, reply in cases(name, definition):
        digest.update(repr((request, value, reply, decode(request, value, reply))).encode("utf-8"))
        count += 1
    return {"values": count, "sha256": digest.hexdigest()}
