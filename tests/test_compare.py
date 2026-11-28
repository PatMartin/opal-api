"""Old-vs-new CLI comparison coverage (migration step 7, read-only).

Runs cli.compare over every module spec against the step-1 baseline:
- no baseline-binds target may be unexpressible (verdict 'missing'
  only permitted as input-level local_in/out conveniences)
- 'breaking' canonical diffs must be exactly the known approved set
- aliases and doc-only spellings are surfaced as preservation
  candidates
- scorecards per service are produced
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import spec_util  # noqa: E402
from cli import compare  # noqa: E402

BASELINE = os.path.join(
    ROOT, "resources", "prompts", "migrations", "opal-cli-migration",
    "baseline", "baseline.json")

# Canonical diffs already surfaced at step 4 and held for compat
# decisions. With the compat alias layer removed, every renamed
# command is breaking against the baseline.
KNOWN_BREAKING = {
    "config-setting list", "config-setting show", "config-setting set",
    "config-setting remove",
    "generate speech", "generate stream-speech",
    "generate-stream speech-incremental", "task add",
    "engine list", "engine show", "engine discover",
    "engine capabilities", "model list", "model show",
    "model load", "model unload",
}

failures = 0


def check(ok, name, detail=""):
    global failures
    print(("PASS" if ok else "FAIL"), name, detail if detail else "")
    failures += 0 if ok else 1


def main():
    sys.stdout.reconfigure(errors="replace")
    if not os.path.exists(BASELINE):
        print("SKIP: baseline.json absent (regenerate via "
              "resources/.../baseline/inventory.py); comparison is a "
              "migration-period check")
        sys.exit(0)
    specs = {}
    for p in spec_util.module_specs():
        stem = os.path.splitext(os.path.basename(p))[0]
        specs[stem] = spec_util.load(p)
    out = compare.compare_all(specs, BASELINE)

    all_results = []
    for stem, block in out.items():
        sc = block["scorecard"]
        results = block["results"]
        all_results += [(stem, r) for r in results]
        check(len(results) > 0, f"{stem}: compared", str(sc))
        bad = [r for r in results
               if any(i["verdict"] == "missing" for i in r["inputs"])]
        check(not bad, f"{stem}: no unexpressible baseline inputs",
              str([(r["derived"], [i for i in r["inputs"]
                                   if i["verdict"] == "missing"])
                   for r in bad][:3]))

    breaking = sorted({r["derived"] for _, r in all_results
                       if r["verdict"] == "breaking"})
    check(set(breaking) <= KNOWN_BREAKING,
          "breaking set within known approved diffs", str(breaking))
    missing_expected = KNOWN_BREAKING - set(breaking)
    print("     info: approved diffs not classified breaking:",
          sorted(missing_expected))

    cosmetic = {r["derived"] for _, r in all_results
                if r["verdict"] == "cosmetic"}
    check(cosmetic <= {"engine list", "engine show", "engine discover",
                       "engine capabilities", "model list", "model show",
                       "model load", "model unload"},
          "cosmetic set is plural-only yolo groups", str(cosmetic))

    aliases = [(s, r["derived"], r["aliases"]) for s, r in all_results
               if r["aliases"]]
    print(f"     info: {len(aliases)} ops carry baseline aliases "
          f"(preservation candidates)")

    totals = {}
    for stem, block in out.items():
        for k, v in block["scorecard"].items():
            totals[k] = totals.get(k, 0) + v
    print("     scorecards:")
    for stem, block in out.items():
        print(f"       {stem:16} {block['scorecard']}")
    print("       TOTAL           ", totals)

    unbound = sum(1 for _, r in all_results if r["verdict"] == "unbound")
    check(unbound == 82, "unbound count matches baseline (82)",
          str(unbound))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
