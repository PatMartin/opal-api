"""OPAL health surface — contract conformance suite.

The /api/v1/health/ report plus the /api/v1/health/live and
/api/v1/health/ready machine probes are removed entirely from the
contracts (kernel v0.6.0+): no kernel Path Items, no OpalHealthReport /
OpalHealthProbe schemas, no x-opal-health-details extension, no `health`
commands, and no `service health` / `info health` compat aliases (their
canonical target no longer exists).

Enforces, for every published module contract discovered recursively under
openapi/ (top-level services plus nested modules such as openapi/engines/,
excluding the shared kernel):

* no module mounts a /api/v1/health* route, declares a `health` tag, or
  carries an x-opal-health-details extension
* the kernel carries no health Path Items and no OpalHealthReport /
  OpalHealthProbe schemas
* no `health` group commands are derived anywhere; `service health` and
  `info health` are gone from the compat aliases
* retired routes stay absent everywhere: /api/v1/info/, /api/v1/info/ping,
  /api/v1/stats/, /api/v1/health/audio_devices (source, resolved, bundle)
* negative discovery proofs: a reintroduced health mount and a
  reintroduced x-opal-health-details extension are caught
"""
import copy
import os
import sys

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_util  # noqa: E402

failures = 0


def check(cond, msg):
    global failures
    print(("PASS" if cond else "FAIL"), msg)
    if not cond:
        failures += 1


HEALTH_PATHS = ("/api/v1/health/", "/api/v1/health/live",
                "/api/v1/health/ready")
RETIRED = ["/api/v1/info/", "/api/v1/info/ping", "/api/v1/stats/",
           "/api/v1/health/audio_devices"]
REMOVED = ("OpalHealthReport", "OpalHealthProbe", "health_live",
           "health_ready")


def check_source(d, spec_path, name, quiet=False):
    local = []

    def c(cond, msg):
        if not cond:
            local.append(msg)
        if not quiet:
            check(cond, f"{name}: {msg}")

    paths = d.get("paths", {})
    c(not any("/health" in p for p in paths),
      "no health routes mounted")
    c(not any(t.get("name") == "health"
              for t in d.get("tags", []) if isinstance(t, dict)),
      "no orphaned 'health' tag")
    c("x-opal-health-details" not in d,
      "no x-opal-health-details extension")
    raw = yaml.dump(d)
    for item in REMOVED:
        c(item not in raw, f"no reference to removed kernel item {item}")
    for p in RETIRED:
        c(p not in paths, f"retired route {p} absent")
    c(not any(t.get("name") == "info" for t in d.get("tags", []) if isinstance(t, dict)),
      "no orphaned 'info' tag")
    return local


def derived_tails(d, name):
    from cli import derive as _d
    return {c.tail: c for c in _d.derive(d, stem=name).commands}


def check_resolved(d, name, quiet=False):
    local = []

    def c(cond, msg):
        if not cond:
            local.append(msg)
        if not quiet:
            check(cond, f"{name}: {msg}")

    paths = d.get("paths", {})
    tails = derived_tails(d, name)
    c(not any("/health" in p for p in paths),
      "resolved spec has no health routes")
    health_cmds = [t for t in tails
                   if t == "health" or t.startswith("health ")]
    c(not health_cmds,
      f"no 'health' group commands ({health_cmds})")
    info_cmds = [t for t in tails if t == "info" or t.startswith("info ")]
    c(not info_cmds,
      f"no 'info' group commands ({info_cmds})")
    schemas = d.get("components", {}).get("schemas", {})
    c(not any(s in schemas for s in
              ("OpalHealthReport", "OpalHealthProbe")),
      "resolved spec has no health schemas")
    for p in RETIRED:
        c(p not in paths, f"retired route {p} absent")
    return local


def main():
    specs = spec_util.module_specs()
    docs, sources, spec_paths = {}, {}, {}
    for path in specs:
        name = os.path.splitext(os.path.basename(path))[0]
        spec_paths[name] = path
        sources[name] = yaml.safe_load(open(path, encoding="utf-8"))
        check_source(sources[name], path, name)
        docs[name] = spec_util.load(path)
        check_resolved(docs[name], name)

    # -- kernel source of truth ------------------------------------------------
    kd = yaml.safe_load(open(spec_util.KERNEL_PATH, encoding="utf-8"))
    ks = kd["components"]["schemas"]
    kp = kd["components"]["pathItems"]
    check(not any("health" in item for item in kp),
          "kernel: no health Path Items")
    check(not any(s in ks for s in
                  ("OpalHealthReport", "OpalHealthProbe")),
          "kernel: OpalHealthReport/OpalHealthProbe removed")
    check(all("x-opal-cli" not in v
              for item in kp.values()
              for v in (item or {}).values() if isinstance(v, dict)),
          "kernel Path Items carry no x-opal-cli (derivation is the source)")
    check("info" not in kp and "info_ping" not in kp,
          "kernel: retired info/info_ping Path Items removed")
    check(kd["info"]["version"] == "0.7.0",
          "kernel: version is 0.7.0")

    # -- compat aliases whose target is gone ------------------------------------
    from cli import compat as _compat
    check("service health" not in _compat.UNIVERSAL_TAIL_ALIASES,
          "compat: 'service health' alias removed")
    check("info health" not in _compat.UNIVERSAL_TAIL_ALIASES,
          "compat: 'info health' alias removed")

    # -- generated bundles -------------------------------------------------------
    for name in sorted(spec_paths):
        bpath = os.path.join(spec_util.ROOT, "dist", name + ".yaml")
        if not os.path.exists(bpath):
            check(True, f"{name}: bundle check skipped (run npm run bundle first)")
            continue
        bd = yaml.safe_load(open(bpath, encoding="utf-8"))
        check_resolved(bd, name + " bundle")

    # -- negative discovery proofs ------------------------------------------------
    victim = copy.deepcopy(sources["opal_bus"])
    victim["paths"]["/api/v1/health/"] = {
        "$ref": "./shared/opal_kernel.yaml#/components/pathItems/health"}
    found = check_source(victim, spec_paths["opal_bus"],
                         "nonconforming-mount", quiet=True)
    check(any("health" in m for m in found),
          "negative discovery: a reintroduced health mount is caught")

    victim2 = copy.deepcopy(sources["opal_bus"])
    victim2["x-opal-health-details"] = {"version": "1.0", "members": {}}
    found = check_source(victim2, spec_paths["opal_bus"],
                         "nonconforming-extension", quiet=True)
    check(any("x-opal-health-details" in m for m in found),
          "negative discovery: a reintroduced x-opal-health-details is caught")

    victim3 = copy.deepcopy(docs["opal_bus"])
    victim3["paths"]["/api/v1/info/ping"] = {
        "get": {"operationId": "opal_info_ping",
                "responses": {"200": {"description": "x"}}}}
    found = check_resolved(victim3, "nonconforming-probe", quiet=True)
    check(any("info" in m for m in found),
          "negative discovery: reintroduced legacy 'info' command is caught")

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
