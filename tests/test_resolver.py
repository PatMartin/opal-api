"""Resolver tests: cli.openapi + spec_util normalization.

Asserts the normalized (fully resolved) operation inventory matches the
Step 1 baseline counts exactly, that kernel Path Item mounts resolve on
every module, that refs internalize cleanly, and that missing/circular
references are handled safely.
"""
import os
import sys
import tempfile

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import spec_util  # noqa: E402
import cli.openapi as openapi  # noqa: E402

failures = 0
METHODS = openapi.METHODS

# Step 1 baseline operation counts (paths, operations) per module spec.
EXPECTED = {
    "opal_bus.yaml": (22, 36),
    "opal_listen.yaml": (34, 54),
    "opal_look.yaml": (29, 36),
    "opal_say.yaml": (18, 26),
    "opal_think.yaml": (19, 27),
    os.path.join("engines", "opal_look_yolo.yaml"): (23, 28),
}
KERNEL_OPS = 19
KERNEL_ITEMS = 13


def check(ok, name, detail=""):
    global failures
    print(("PASS" if ok else "FAIL"), name, detail if detail else "")
    failures += 0 if ok else 1


def ops_of(spec):
    return [(p, m, item, o) for p, m, item, o in openapi.operations(spec)]


def refs_in(node):
    out = []
    if isinstance(node, dict):
        if isinstance(node.get("$ref"), str):
            out.append(node["$ref"])
        for v in node.values():
            out += refs_in(v)
    elif isinstance(node, list):
        for v in node:
            out += refs_in(v)
    return out


def main():
    specs = spec_util.module_specs()
    check(len(specs) == len(EXPECTED),
          "all module specs discovered",
          f"{len(specs)} vs {len(EXPECTED)}")

    total = 0
    for path in specs:
        name = os.path.relpath(path, os.path.join(ROOT, "openapi"))
        spec = spec_util.load(path)
        ops = ops_of(spec)
        n_paths = len(spec.get("paths") or {})
        exp_p, exp_o = EXPECTED[name]
        check(n_paths == exp_p and len(ops) == exp_o,
              f"{name}: inventory {n_paths} paths / {len(ops)} ops",
              f"expected {exp_p}/{exp_o}")
        total += len(ops)
        check(all(o.get("operationId") for _, _, _, o in ops),
              f"{name}: every operation has operationId")
        # file-qualified refs fully internalized
        bad = [r for r in refs_in(spec) if not r.startswith("#")]
        check(not bad, f"{name}: no external refs remain", str(bad[:2]))
        # every internal ref resolves inside the document
        unresolved = []
        for r in refs_in(spec):
            frag = r.lstrip("#/").split("/")
            node = spec
            try:
                for part in frag:
                    node = node[part.replace("~1", "/").replace("~0", "~")]
            except (KeyError, TypeError):
                unresolved.append(r)
        check(not unresolved,
              f"{name}: all internal refs resolve", str(unresolved[:2]))
    check(total == 207, "total module operations = 207", str(total))

    # kernel path items resolve: mounted ops appear on every module
    kern = openapi.resolve(spec_util.KERNEL_PATH)
    items = kern["components"]["pathItems"]
    check(len(items) == KERNEL_ITEMS, "kernel path item count",
          str(len(items)))
    kops = [(n, m) for n, i in items.items()
            for m in METHODS if isinstance(i.get(m), dict)]
    check(len(kops) == KERNEL_OPS, "kernel operations", str(len(kops)))

    # mounted ops resolve identically on each module that mounts them
    per_mod = {}
    for path in specs:
        name = os.path.basename(path)
        spec = spec_util.load(path)
        per_mod[name] = {(o.get("operationId"), p, m)
                         for p, m, _, o in ops_of(spec)}
    settings = [n for n, s in per_mod.items()
                if ("opal_setting_list", "/api/v1/config/setting/", "get") in s]
    check(len(settings) == 6,
          "mounted kernel settings op resolves on all modules",
          str(settings))

    # inherited parameters survive: PUT /config/setting/{key} carries If-Match
    for path in specs:
        spec = spec_util.load(path)
        stem = os.path.basename(path)
        item = spec["paths"].get("/api/v1/config/setting/{key}", {})
        names = {p.get("name")
                 for p in (item.get("parameters") or [])
                 + ((item.get("put") or {}).get("parameters") or [])}
        check("If-Match" in names,
              f"{stem}: inherited If-Match param")

    # zero x-opal-cli dependency: the resolved specs carry no CLI
    # vendor extensions anywhere
    for path in specs:
        spec = spec_util.load(path)
        found = []

        def _scan(node):
            if isinstance(node, dict):
                for k, v in node.items():
                    if str(k).startswith("x-opal-cli"):
                        found.append(k)
                    else:
                        _scan(v)
            elif isinstance(node, list):
                for v in node:
                    _scan(v)
        _scan(spec)
        check(not found,
              f"{os.path.basename(path)}: no x-opal-cli* keys remain",
              str(found[:4]))

    # --- ref safety fixtures ---
    tmp = tempfile.mkdtemp()
    cyc = os.path.join(tmp, "cycle.yaml")
    with open(cyc, "w", encoding="utf-8") as f:
        yaml.safe_dump({
            "openapi": "3.1.0", "info": {"title": "t", "version": "1"},
            "paths": {},
            "components": {"schemas": {
                "A": {"type": "object",
                      "properties": {"b": {"$ref": "#/components/schemas/B"}}},
                "B": {"type": "object",
                      "properties": {"a": {"$ref": "#/components/schemas/A"}}},
            }}}, f)
    rs = openapi.resolve(cyc)
    back = (rs["components"]["schemas"]["A"]["properties"]["b"]
            ["properties"]["a"]["properties"]["b"])
    check(isinstance(back.get("$ref"), str),
          "circular ref left intact (no hang/truncation)",
          str(back)[:60])

    missing = os.path.join(tmp, "missing.yaml")
    with open(missing, "w", encoding="utf-8") as f:
        yaml.safe_dump({"openapi": "3.1.0",
                        "info": {"title": "t", "version": "1"},
                        "paths": {"/x": {"get": {
                            "operationId": "x",
                            "responses": {"200": {
                                "$ref": "./nope.yaml#/components/r"}}}}}}, f)
    try:
        openapi.resolve(missing)
        check(False, "missing ref document raises RefError")
    except openapi.RefError as e:
        check("nope.yaml" in str(e), "missing ref document raises RefError",
              str(e)[:70])

    badptr = os.path.join(tmp, "badptr.yaml")
    with open(badptr, "w", encoding="utf-8") as f:
        yaml.safe_dump({"openapi": "3.1.0",
                        "info": {"title": "t", "version": "1"},
                        "paths": {"/x": {"get": {
                            "operationId": "x",
                            "responses": {"200": {
                                "$ref": "#/components/schemas/Nope"}}}}},
                        "components": {"schemas": {}}}, f)
    try:
        openapi.resolve(badptr)
        check(False, "bad pointer raises RefError")
    except openapi.RefError as e:
        check("Nope" in str(e), "bad pointer raises RefError", str(e)[:70])

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
