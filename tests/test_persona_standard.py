"""OPAL shared persona surface — contract conformance suite.

Persona is simply a string (kernel schema `OpalPersona`, kernel v0.6.0+).
The earlier structured persona contract - registered records with
per-service bindings, owner resolution, and /api/v1/persona CRUD +
validate routes - is deprecated and removed.

Enforces, for every published module contract discovered recursively under
openapi/ (top-level services plus nested modules such as openapi/engines/,
excluding the shared kernel):

* the kernel defines `OpalPersona` as a constrained string schema and
  carries no persona Path Items, no `OpalPersonaIdParameter`, and none of
  the removed structured schemas (OpalPersonaCreate/Update/Read/Ref)
* no module mounts a persona route or declares a `personas` snapshot
  resource section
* modules that accept a persona pass it as a `persona` field typed by the
  kernel `OpalPersona` string (say generate/stream requests; think
  task/session create plus the session/task projection)
* the `persona` field derives a `--persona` CLI flag where present
* negative discovery proofs: a reintroduced persona mount, a `personas`
  snapshot section, and a non-string persona field are all caught
"""
import copy
import os
import sys

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spec_util  # noqa: E402

failures = 0

PERSONA_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]*$"
REMOVED_SCHEMAS = ("OpalPersonaCreate", "OpalPersonaUpdate",
                   "OpalPersonaRead", "OpalPersonaRef")


def check(cond, msg):
    global failures
    print(("PASS" if cond else "FAIL"), msg)
    if not cond:
        failures += 1


def persona_field_is_string(prop, doc=None):
    """A `persona` property must be the kernel string schema, optionally
    wrapped in anyOf/oneOf with a null branch. Local `#/components/...`
    $refs are dereferenced when `doc` is supplied (bundles keep refs)."""
    candidates = [prop]
    for union in ("anyOf", "oneOf"):
        if isinstance(prop, dict) and isinstance(prop.get(union), list):
            candidates = prop[union]
    out = []
    for c in candidates:
        if isinstance(c, dict) and "$ref" in c and doc is not None:
            ref = c["$ref"]
            if ref.startswith("#/components/schemas/"):
                c = doc.get("components", {}).get("schemas", {}).get(
                    ref.rsplit("/", 1)[-1], c)
        out.append(c)
    return any(isinstance(c, dict) and c.get("type") == "string"
               and c.get("pattern") == PERSONA_PATTERN
               for c in out)


def check_source(d, spec_path, name, quiet=False):
    local = []

    def c(cond, msg):
        if not cond:
            local.append(msg)
        if not quiet:
            check(cond, f"{name}: {msg}")

    paths = d.get("paths", {})
    c(not any("/persona" in p for p in paths),
      "no persona routes mounted")
    c("personas" not in ((d.get("x-opal-snapshot") or {}).get("resources")
                         or []),
      "snapshot resources exclude personas")
    raw = yaml.dump(d)
    for item in REMOVED_SCHEMAS + ("OpalPersonaIdParameter",
                                   "persona_collection", "persona_item",
                                   "persona_validate"):
        c(item not in raw, f"no reference to removed kernel item {item}")
    return local


def bound_map(d, name):
    from cli import derive as _d, bind as _b
    dv = _d.derive(d, stem=name)
    bound = _b.bind_all(dv, d)[0]
    return {f"{bc.command.path}|{bc.command.method}": bc for bc in bound}


def check_resolved(d, name, quiet=False):
    local = []

    def c(cond, msg):
        if not cond:
            local.append(msg)
        if not quiet:
            check(cond, f"{name}: {msg}")

    paths = d.get("paths", {})
    c(not any("/persona" in p for p in paths),
      "resolved spec has no persona routes")
    schemas = d.get("components", {}).get("schemas", {})
    c(not any(s in schemas for s in REMOVED_SCHEMAS),
      "resolved spec has no structured persona schemas")

    # every `persona` property in every schema is the kernel string
    def walk(node, trail=""):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "persona" and isinstance(v, dict) \
                        and (v.get("type") or v.get("anyOf")
                             or v.get("oneOf") or v.get("$ref")):
                    c(persona_field_is_string(v, d),
                      f"`persona` field is the OpalPersona string at {trail}")
                walk(v, f"{trail}.{k}" if trail else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{trail}[{i}]")

    walk(schemas)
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

    # -- kernel source of truth -------------------------------------------------
    kd = yaml.safe_load(open(spec_util.KERNEL_PATH, encoding="utf-8"))
    ks = kd["components"]["schemas"]
    kp = kd["components"]["pathItems"]
    check(ks.get("OpalPersona", {}).get("type") == "string"
          and ks["OpalPersona"].get("pattern") == PERSONA_PATTERN,
          "kernel: OpalPersona is the constrained string schema")
    check(not any(s in ks for s in REMOVED_SCHEMAS),
          "kernel: structured persona schemas removed")
    check("OpalPersonaIdParameter" not in kd["components"]["parameters"],
          "kernel: OpalPersonaIdParameter removed")
    check(not any("persona" in item for item in kp),
          "kernel: no persona Path Items")
    check("x-opal-persona" in kd,
          "kernel: x-opal-persona documents the string convention")
    check(kd["info"]["version"] == "0.7.0",
          "kernel: version is 0.7.0")

    # -- persona-accepting surfaces ----------------------------------------------
    say = docs["opal_say"]["components"]["schemas"]["GenerateRequestBase"]
    check(persona_field_is_string(say["properties"]["persona"],
                                  docs["opal_say"]),
          "say: GenerateRequestBase.persona is OpalPersona")
    check("persona_id" not in say["properties"],
          "say: persona_id field removed")
    sb = bound_map(docs["opal_say"], "opal_say")
    gen = sb["/api/v1/generate|post"]
    check(any(o.api_name == "persona" for o in gen.body.flags),
          "say: `generate` derives a --persona flag")

    think = docs["opal_think"]["components"]["schemas"]
    for schema, field in (("TaskCreate", "persona"),
                          ("SessionCreate", "persona"),
                          ("Session", "persona"),
                          ("Task", "persona")):
        check(persona_field_is_string(
            think[schema]["properties"].get(field, {}), docs["opal_think"]),
            f"think: {schema}.{field} is OpalPersona")
        check("persona_id" not in think[schema]["properties"],
              f"think: {schema}.persona_id removed")

    # -- generated bundles --------------------------------------------------------
    for name in sorted(spec_paths):
        bpath = os.path.join(spec_util.ROOT, "dist", name + ".yaml")
        if not os.path.exists(bpath):
            check(True, f"{name}: bundle check skipped (run npm run bundle first)")
            continue
        bd = yaml.safe_load(open(bpath, encoding="utf-8"))
        check_resolved(bd, name + " bundle")

    # -- negative discovery proofs -------------------------------------------------
    victim = copy.deepcopy(sources["opal_bus"])
    victim["paths"]["/api/v1/persona/"] = {
        "$ref": "./shared/opal_kernel.yaml#/components/pathItems/"
                "persona_collection"}
    found = check_source(victim, spec_paths["opal_bus"],
                         "nonconforming-mount", quiet=True)
    check(any("persona" in m for m in found),
          "negative discovery: a reintroduced persona mount is caught")

    victim2 = copy.deepcopy(sources["opal_bus"])
    victim2["x-opal-snapshot"]["resources"].append("personas")
    found = check_source(victim2, spec_paths["opal_bus"],
                         "nonconforming-snapshot", quiet=True)
    check(any("personas" in m for m in found),
          "negative discovery: a personas snapshot section is caught")

    victim3 = copy.deepcopy(docs["opal_say"])
    victim3["components"]["schemas"]["GenerateRequestBase"]["properties"][
        "persona"] = {"type": "object"}
    found = check_resolved(victim3, "nonconforming-field", quiet=True)
    check(any("OpalPersona string" in m for m in found),
          "negative discovery: a non-string persona field is caught")

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
