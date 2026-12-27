#!/usr/bin/env python3
"""Freeze a baseline snapshot under pdk_validation/baselines/<name>/ from a COMMITTED tree.

Copies each file as it is in `--commit` (default HEAD; never the working tree, so an
uncommitted edit cannot leak into a baseline), runs the corner regression for the record, and
writes MANIFEST.json. The file set is the v2_2 snapshot's set plus every output that
tools/regenerate_all.py declares, so a later comparison has a like-for-like partner.

    python tools/freeze_baseline.py v3_0
    python tools/freeze_baseline.py v3_0 --commit <sha>

Refuses to overwrite an existing snapshot: a baseline you are willing to rewrite cannot tell
you that something moved (pdk_validation/baselines/README.md).
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BASE = REPO / "pdk_validation" / "baselines"
sys.path.insert(0, str(REPO / "tools"))
import regenerate_all as RA  # noqa: E402


def git(*a) -> str:
    return subprocess.run(["git", *a], cwd=REPO, capture_output=True, text=True,
                          check=True, encoding="utf-8").stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--commit", default="HEAD")
    a = ap.parse_args()
    out = BASE / a.name
    if out.exists():
        raise SystemExit("freeze_baseline: %s exists; baselines are never rewritten" % out)
    sha = git("rev-parse", a.commit).strip()
    prior = json.loads((BASE / "v2_2" / "MANIFEST.json").read_text(encoding="utf-8"))["files"]
    files = sorted(set(prior) | set(RA.outputs(RA.STEPS)))
    tracked = set(git("ls-tree", "-r", "--name-only", sha).splitlines())
    missing = [f for f in files if f not in tracked]
    if missing:
        raise SystemExit("freeze_baseline: not in %s: %s" % (sha[:10], missing))
    # run_corners below simulates the WORKING tree's models; they must be the commit's.
    if subprocess.run(["git", "diff", "--quiet", sha, "--", *RA.MODEL_FILES], cwd=REPO).returncode:
        raise SystemExit("freeze_baseline: the working tree's model files differ from %s"
                         % sha[:10])
    for f in files:
        blob = subprocess.run(["git", "show", "%s:%s" % (sha, f)], cwd=REPO,
                              capture_output=True, check=True).stdout
        dst = out / f
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(blob)
    r = subprocess.run([sys.executable, "pdk_validation/regression/run_corners.py"], cwd=REPO,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    (out / "run_corners_output.txt").write_text(r.stdout + r.stderr, encoding="utf-8",
                                                newline="\n")
    last = [ln for ln in (r.stdout + r.stderr).splitlines() if ln.strip()][-1:]
    man = {"frozen_from_commit": sha,
           "describe": git("describe", "--tags", "--always", sha).strip(),
           "run_corners": {"exit_code": r.returncode, "last_line": last[0].strip() if last else ""},
           "files": files}
    (out / "MANIFEST.json").write_text(json.dumps(man, indent=1) + "\n", encoding="utf-8",
                                       newline="\n")
    print("froze %d files from %s into %s; run_corners exit %d"
          % (len(files), sha[:10], out.relative_to(REPO), r.returncode))
    return 0


if __name__ == "__main__":
    sys.exit(main())
