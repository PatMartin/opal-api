"""Command-hierarchy derivation coverage (migration step 4).

Every operation in every published module must derive exactly one unique
command, with zero collisions and zero underived ops. Where a baseline
x-opal-cli binding exists the derived tail is compared; the only allowed
differences are the approved categories (preserved `config setting`
parent, yolo plural normalization).
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import spec_util  # noqa: E402
from cli import derive as D  # noqa: E402

failures = 0


def check(ok, name, detail=""):
    global failures
    print(("PASS" if ok else "FAIL"), name, detail if detail else "")
    failures += 0 if ok else 1


EXPECTED_OPS = {"opal_bus": 36, "opal_listen": 54, "opal_look": 36,
                "opal_say": 26, "opal_think": 27, "opal_look_yolo": 28}

# approved derived-vs-binding differences: path -> (derived, bound)
SHARED_DIFFS = {
    "/api/v1/config/setting/|get": ("config-setting list",
                                    "config setting list"),
    "/api/v1/config/setting/{key}|get": ("config-setting show",
                                         "config setting show"),
    "/api/v1/config/setting/{key}|put": ("config-setting set",
                                         "config setting set"),
    "/api/v1/config/setting/{key}|delete": ("config-setting remove",
                                           "config setting remove"),
}
YOLO_DIFFS = {
    "/api/v1/engine/|get": ("engine list", "engines list"),
    "/api/v1/engine/discover|post": ("engine discover",
                                     "engines discover"),
    "/api/v1/engine/{engine_id}|get": ("engine show", "engines show"),
    "/api/v1/engine/{engine_id}/capabilities|get":
        ("engine capabilities", "engines capabilities"),
    "/api/v1/model/|get": ("model list", "models list"),
    "/api/v1/model/{model_id}|get": ("model show", "models show"),
    "/api/v1/model/{model_id}/load|post": ("model load", "models load"),
    "/api/v1/model/{model_id}/unload|post": ("model unload",
                                            "models unload"),
}

# representative derivations that must hold on every module
SPOT = {
    "/api/v1/profile/|get": "profile list",
    "/api/v1/profile/{profile_id}/activate|post": "profile activate",
    "/api/v1/config/save|post": "config save",
    "/api/v1/service/log|get": "service log",
}


def baseline_tails(stem):
    """Pre-removal x-opal-cli canonicals from the step-1 baseline, when
    the migration baseline file exists (regenerable via inventory.py)."""
    path = os.path.join(ROOT, "resources", "prompts", "migrations",
                        "opal-cli-migration", "baseline",
                        "baseline.json")
    if not os.path.exists(path):
        return None
    import json
    b = json.load(open(path, encoding="utf-8"))
    out = {}
    for s in b["services"]:
        if s["service"] != stem:
            continue
        for r in s["operations"]:
            c = r.get("cli") or {}
            tail = " ".join(t for t in (c.get("parent"), c.get("group"),
                                        c.get("command")) if t)
            if tail:
                out[f"{r['path']}|{r['method']}"] = tail
    return out


def main():
    specs = spec_util.module_specs()
    total = 0
    for path in specs:
        stem = os.path.splitext(os.path.basename(path))[0]
        spec = spec_util.load(path)
        dv = D.derive(spec, stem=stem)
        ops = {f"{c.path}|{c.method}": c for c in dv.commands}
        total += len(dv.commands)

        check(len(dv.commands) == EXPECTED_OPS[stem],
              f"{stem}: {len(dv.commands)} commands derived",
              f"expected {EXPECTED_OPS[stem]}")
        check(not dv.underived, f"{stem}: zero underived",
              str([u.path for u in dv.underived][:4]))
        check(not dv.collisions, f"{stem}: zero collisions",
              str(list(dv.collisions)[:4]))

        # every baseline-bound op either matches exactly or is an
        # approved diff (skipped when the migration baseline file is
        # absent, e.g. a fresh clone)
        btails = baseline_tails(stem)
        if btails is None:
            print(f"     skip {stem}: baseline.json absent - "
                  "legacy-diff check skipped")
        else:
            bound, exact, diffs = 0, 0, {}
            for key, tail in btails.items():
                bound += 1
                got = ops[key].tail
                if got == tail:
                    exact += 1
                else:
                    diffs[key] = (got, tail)
            want = dict(SHARED_DIFFS)
            if stem == "opal_look_yolo":
                want.update(YOLO_DIFFS)
            check(diffs == want, f"{stem}: only approved diffs "
                  f"({bound} bound, {exact} exact)",
                  f"unexpected: {dict(list(diffs.items())[:3])}")

        for key, tail in SPOT.items():
            if key in ops:
                check(ops[key].tail == tail, f"{stem}: {key} -> {tail}",
                      ops[key].tail)

        # determinism
        again = D.derive(spec, stem=stem)
        check([c.tail for c in dv.commands]
              == [c.tail for c in again.commands],
              f"{stem}: derivation is deterministic")

    check(total == 207, "all 207 module operations derive", str(total))

    # module-specific derivations recovered from opids
    look = D.derive(spec_util.load(
        os.path.join(ROOT, "openapi", "opal_look.yaml")), stem="opal_look")
    lo = {f"{c.path}|{c.method}": c.tail for c in look.commands}
    for key, tail in {
        "/api/v1/stream/{stream_id}/events|get": "stream watch",
        "/api/v1/stream/{stream_id}/video|get": "stream watch-video",
        "/api/v1/stream/{stream_id}/snapshot|get": "stream snapshot",
        "/api/v1/stream/{stream_id}/metrics|get": "stream metrics",
        "/api/v1/engine/{engine_id}/capabilities|get":
            "engine capabilities",
        "/api/v1/engine/discover|post": "engine discover",
        "/api/v1/predict|post": "predict image",
        "/api/v1/model/{model_id}/load|post": "model load",
    }.items():
        check(lo.get(key) == tail, f"look: {key} -> {tail}",
              str(lo.get(key)))

    lis = D.derive(spec_util.load(
        os.path.join(ROOT, "openapi", "opal_listen.yaml")),
        stem="opal_listen")
    li = {f"{c.path}|{c.method}": c.tail for c in lis.commands}
    for key, tail in {
        "/api/v1/intent/{intent_id}/phrase|get": "intent-phrase list",
        "/api/v1/slot/{slot_id}/value|get": "slot-value list",
        "/api/v1/slot/{slot_id}/value/{value_id}/alias|get":
            "slot-value-alias list",
        "/api/v1/failed_utterance/|get": "failed-utterance list",
        "/api/v1/recognition/status|get": "recognition status",
        "/api/v1/recognition/test_text|post": "recognition test-text",
        "/api/v1/performance/last|get": "performance last",
    }.items():
        check(li.get(key) == tail, f"listen: {key} -> {tail}",
              str(li.get(key)))

    say = D.derive(spec_util.load(
        os.path.join(ROOT, "openapi", "opal_say.yaml")), stem="opal_say")
    sa = {f"{c.path}|{c.method}": c.tail for c in say.commands}
    for key, tail in {
        "/api/v1/voice/{voice_id}/validate|post": "voice validate",
        "/api/v1/voice/{voice_id}/test|post": "voice test",
        "/api/v1/generate|post": "generate speech",
        "/api/v1/generate/stream|post": "generate stream-speech",
        "/api/v1/generate/stream/incremental|post":
            "generate-stream speech-incremental",
    }.items():
        check(sa.get(key) == tail, f"say: {key} -> {tail}",
              str(sa.get(key)))

    yolo = D.derive(spec_util.load(
        os.path.join(ROOT, "openapi", "engines", "opal_look_yolo.yaml")),
        stem="opal_look_yolo")
    yo = {f"{c.path}|{c.method}": c.tail for c in yolo.commands}
    check(yo.get("/api/v1/predict|post") == "predict",
          "yolo: /predict collapses to top-level", str(yo.get(
              "/api/v1/predict|post")))
    check(yo.get("/api/v1/predict/frame|post") == "predict frame",
          "yolo: predict frame", str(yo.get("/api/v1/predict/frame|post")))

    # kernel-mounted ops derive identically on every module
    kernel_tails = {}
    divergent = []
    for path in specs:
        stem = os.path.splitext(os.path.basename(path))[0]
        dv = D.derive(spec_util.load(path), stem=stem)
        for c in dv.commands:
            if c.operation_id and c.operation_id.startswith("opal_"):
                key = (c.operation_id, c.path, c.method)
                if kernel_tails.setdefault(key, c.tail) != c.tail:
                    divergent.append((stem, key))
    check(not divergent,
          "kernel-mounted ops derive identically on all modules",
          str(divergent[:3]))

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
