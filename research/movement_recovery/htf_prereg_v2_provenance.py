"""Provenance step of the v2 pre-registration addendum: hash the members the frozen scorer uses against the archive's
own SHA256SUMS / frozen_inputs.sha256 (only entries for used members), then extract those members (untracked).

    python htf_prereg_v2_provenance.py ZIP OUT_JSON EXTRACT_DIR
"""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from htf_prereg_v2 import STRUCTURAL  # noqa: E402

PROVENANCE = ("c3_combination/SHA256SUMS", "c3_combination/frozen_inputs.sha256")


def main(zpath, out_json, extract):
    z = zipfile.ZipFile(zpath)
    used = {i.filename: z.read(i) for i in z.infolist() if not i.is_dir() and "/input/" in "/" + i.filename
            and STRUCTURAL.match(i.filename.rsplit("/", 1)[-1])}
    rep = {"used": sorted(used), "checks": {}, "ok": True}
    for pf in PROVENANCE:
        lines = z.read(pf).decode("utf-8").splitlines()
        found = {}
        for ln in lines:
            parts = ln.split()
            if len(parts) < 2:
                continue
            h, name = parts[0], parts[-1].lstrip("*")
            for member, data in used.items():
                n = name[2:] if name.startswith("./") else name
                if n in (member, member.split("/", 1)[-1]):
                    found[member] = dict(listed_as=name, matches=hashlib.sha256(data).hexdigest() == h)
        rep["checks"][pf] = found
        rep["ok"] = rep["ok"] and all(v["matches"] for v in found.values())
    rep["used_not_listed_anywhere"] = [m for m in used if not any(m in rep["checks"][p] for p in PROVENANCE)]
    ex = Path(extract)
    ex.mkdir(parents=True, exist_ok=True)
    for m, data in used.items():
        (ex / m.rsplit("/", 1)[-1]).write_bytes(data)
    Path(out_json).write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))
    return 0 if rep["ok"] else 2


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
