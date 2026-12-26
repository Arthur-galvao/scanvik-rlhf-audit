"""Record published advisory IDs by exact public lock entry, not app traffic or exploitability."""
import hashlib
import json
import pathlib
import sys
import tomllib
import urllib.request

OSV = "https://api.osv.dev/v1/querybatch"

def catalog(lock):
    raw = lock.read_bytes()
    rows = [(p["name"], p["version"]) for p in tomllib.loads(raw.decode())["package"]
            if p.get("source", {}).get("registry") == "https://pypi.org/simple"]
    assert rows
    body = {"queries": [{"package": {"ecosystem": "PyPI", "name": n}, "version": v}
                        for n, v in rows]}
    req = urllib.request.Request(OSV, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=45) as resp:
        data = json.load(resp)["results"]
    if len(data) != len(rows) or any("next_page_token" in r for r in data):
        raise RuntimeError("Incomplete OSV response")
    return {"source": OSV, "lock_sha256": hashlib.sha256(raw).hexdigest(),
            "records": [{"name": n, "version": v, "advisory_ids": sorted(v["id"] for v in r.get("vulns", []))}
                        for (n,v),r in zip(rows,data)]}

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("python scan.py PATH_TO_UV_LOCK OUTPUT.json")
    pathlib.Path(sys.argv[2]).write_text(json.dumps(catalog(pathlib.Path(sys.argv[1])), indent=2)+"\n")
