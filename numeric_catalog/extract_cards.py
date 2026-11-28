#!/usr/bin/env python3
"""Extract numbered command-card descriptors directly from a supported installed PE."""
import argparse
import hashlib
import json
import struct
from pathlib import Path

EXPECTED_SHA256 = "1a396a77b123bbae46c6a2d92adc2ec6714134c24023ed8218f7a160a80ec162"
DESCRIPTOR_RVA = 0x4C5F48
GROUP_COUNT = 120
RECORD_SIZE = 24


def extract(executable):
    data = Path(executable).read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    if sha != EXPECTED_SHA256:
        raise ValueError("Unsupported executable fingerprint; no output generated.")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe+4] != b"PE\0\0" or struct.unpack_from("<H", data, pe+24)[0] != 0x10B:
        raise ValueError("Expected PE32 executable.")
    base = struct.unpack_from("<I", data, pe+52)[0]
    count = struct.unpack_from("<H", data, pe+6)[0]
    optional_size = struct.unpack_from("<H", data, pe+20)[0]
    sections = []
    for i in range(count):
        pos = pe+24+optional_size+i*40
        _, rva, size, offset = struct.unpack_from("<IIII", data, pos+8)
        sections.append((rva, size, offset))

    def read(rva, size):
        for start, length, offset in sections:
            if start <= rva and rva+size <= start+length:
                return data[offset+rva-start:offset+rva-start+size]
        raise ValueError(f"Unmapped file-backed RVA: {rva:#x}")

    groups = []
    cards = {}
    records = set()
    for group_id in range(GROUP_COUNT):
        descriptor = DESCRIPTOR_RVA + group_id*8
        length, pointer = struct.unpack("<II", read(descriptor, 8))
        if not length:
            if pointer:
                raise ValueError(f"Unexpected nonzero pointer in group {group_id}")
            groups.append({"group_id": group_id, "descriptor_rva": descriptor, "card_id": None, "record_count": 0})
            continue
        if not (1 <= length <= 64 and pointer >= base):
            raise ValueError(f"Invalid group {group_id}")
        start = pointer-base
        card_id = f"card_{start:08x}_{length:02d}"
        groups.append({"group_id": group_id, "descriptor_rva": descriptor, "card_id": card_id, "record_count": length})
        if card_id in cards:
            continue
        rows = []
        for index in range(length):
            rva = start + index*RECORD_SIZE
            raw = read(rva, RECORD_SIZE)
            slot, icon, primary, secondary, click, action, visibility, text_id, target, auxiliary = struct.unpack("<HHIIIBBHHH", raw)
            if slot > 15:
                raise ValueError(f"Unexpected slot {slot} at {rva:#x}")
            for addr in (primary, secondary, click):
                if addr:
                    read(addr-base, 1)
            records.add(rva)
            rows.append({"index": index, "record_rva": rva, "slot": slot, "icon_id": icon,
                         "primary_rva": primary-base if primary else None,
                         "secondary_rva": secondary-base if secondary else None,
                         "click_rva": click-base if click else None,
                         "action_byte": action, "visibility_byte": visibility,
                         "text_id": text_id, "target_word": target, "auxiliary_word": auxiliary})
        cards[card_id] = {"card_id": card_id, "record_rva": start, "record_count": length, "buttons": rows}
    stats = {"groups": len(groups), "nonempty_groups": sum(bool(g["card_id"]) for g in groups),
             "memberships": sum(g["record_count"] for g in groups),
             "distinct_record_addresses": len(records), "distinct_pointer_count_pairs": len(cards)}
    return {"format": "War2NumericCards", "schema_version": 1, "exe_sha256": sha, "stats": stats,
            "groups": groups, "cards": list(cards.values())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = extract(args.exe)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["stats"], indent=2))


if __name__ == "__main__":
    main()

