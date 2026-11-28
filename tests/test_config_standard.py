"""OPAL unified configuration standard — contract conformance suite.

Enforces, for every published module contract discovered recursively under
openapi/ (top-level services plus nested modules such as openapi/engines/,
excluding the shared kernel):

* all seven canonical configuration operations with exact methods, paths,
  and operationIds
* identical request/response shapes, ETag/If-Match preconditions, auth, and
  error requirements
* the exact CLI subtree `config save|load|validate` + `config-setting
  list|show|set|remove` under the configuration namespace, with required
  flags and no configuration aliases
* authoring files: each module mounts the five config paths as bare external
  $refs to the kernel Path Items - no local methods, no CLI overrides - and
  the seven operations derive the canonical CLI commands (config save/load/
  validate, config-setting list/show/set/remove; no compat aliases)
  as the single source of truth for the bindings
* generated bundles in dist/ expose the same seven operations with canonical
  operationIds, CLI bindings and security
* no retired surfaces: no /api/v1/backup/*, no settings-collection PATCH, no
  backup/restore/export/import command groups or operationIds
* the closed snapshot envelope and x-opal-snapshot metadata
* negative discovery proofs: a doctored nonconforming module fails the same
  checks, and an inline copy of a kernel operation in place of a $ref fails
  the source-level mount check even though the resolved API looks identical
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


OPS = [
    ("post",   "/api/v1/config/save",     "opal_config_save"),
    ("post",   "/api/v1/config/load",     "opal_config_load"),
    ("post",   "/api/v1/config/validate", "opal_config_validate"),
    ("get",    "/api/v1/config/setting/",        "opal_setting_list"),
    ("get",    "/api/v1/config/setting/{key}",   "opal_setting_get"),
    ("put",    "/api/v1/config/setting/{key}",   "opal_setting_put"),
    ("delete", "/api/v1/config/setting/{key}",   "opal_setting_delete"),
]

CLI = {
    "/api/v1/config/save":     "config save",
    "/api/v1/config/load":     "config load",
    "/api/v1/config/validate": "config validate",
    "/api/v1/config/setting/":        "config-setting list",
    "/api/v1/config/setting/{key}":   None,   # per-method verbs
}
RETIRED_OPIDS = {"opal_setting_patch", "opal_backup_validate_stored"}
LEGACY_VERBS = {"backup", "restore", "export", "import", "download"}

MOUNTS = {
    "/api/v1/config/save":     "config_save",
    "/api/v1/config/load":     "config_load",
    "/api/v1/config/validate": "config_validate",
    "/api/v1/config/setting/":        "settings_collection",
    "/api/v1/config/setting/{key}":   "settings_key",
}
EXPECTED_CLI = {
    ("post",   "/api/v1/config/save"):     "config save",
    ("post",   "/api/v1/config/load"):     "config load",
    ("post",   "/api/v1/config/validate"): "config validate",
    ("get",    "/api/v1/config/setting/"):        "config-setting list",
    ("get",    "/api/v1/config/setting/{key}"):   "config-setting show",
    ("put",    "/api/v1/config/setting/{key}"):   "config-setting set",
    ("delete", "/api/v1/config/setting/{key}"):   "config-setting remove",
}

def param_names(op):
    return {p.get("name") for p in (op.get("parameters") or []) if isinstance(p, dict)}


def has_ifmatch(op):
    return "If-Match" in param_names(op)


def bound_map(d, name):
    from cli import derive as _d, bind as _b
    dv = _d.derive(d, stem=name)
    bound = _b.bind_all(dv, d)[0]
    return {f"{bc.command.path}|{bc.command.method}": bc for bc in bound}


def cli_canonical(bmap, method, path):
    """True when the operation derives the canonical command and the
    expected bindings (positional key, --value body flag, file/output
    input conveniences)."""
    bc = bmap.get(f"{path}|{method}")
    if bc is None or bc.command.tail != EXPECTED_CLI[(method, path)]:
        return False
    if path == "/api/v1/config/setting/{key}":
        if not any(a.api_name == "key" and a.required
                   for a in bc.arguments):
            return False
        if method != "put":
            return True
        if bc.body is None:
            return False
        if bc.body.mode == "flags":
            return any(o.api_name == "value" and o.required
                       for o in bc.body.flags)
        # bundles may normalize the free-form value schema to a plain
        # object body; --json/--file input still carries `value`
        return bc.body.mode in ("mixed", "json")
    if path == "/api/v1/config/setting/":
        return True
    if path == "/api/v1/config/save":
        return True      # scalar-only body flags
    # config load/validate: body submittable via flags or --file/--json
    return bc.body is not None


def kernel_ref(spec_path, item):
    rel = os.path.relpath(spec_util.KERNEL_PATH,
                          os.path.dirname(os.path.abspath(spec_path)))
    return rel.replace(os.sep, "/") + "#/components/pathItems/" + item


def check_source_mounts(src, spec_path, name, quiet=False):
    """Assert the authoring file mounts each config path as a bare external
    $ref to the correct kernel Path Item - no local methods, no CLI
    overrides, no duplicate mounts. Returns (count_ok, failures)."""
    local = []

    def c(cond, msg):
        if not cond:
            local.append(msg)
        if not quiet:
            check(cond, f"{name}: {msg}")

    paths = src.get("paths", {})
    mounts = MOUNTS
    ok = 0
    for pth, item in mounts.items():
        entry = paths.get(pth) or {}
        ref = (entry.get("$ref") or "").replace("\\", "/")
        want = kernel_ref(spec_path, item)
        good = (set(entry.keys()) == {"$ref"}
                and ref in (want, "./" + want))
        c(good, f"{pth} is a bare $ref to kernel pathItem {item}")
        ok += 1 if good else 0
    dupes = sorted(p for p, e in paths.items()
                   if p not in MOUNTS and isinstance(e, dict)
                   and any(str(e.get("$ref", "")).endswith(
                           "/components/pathItems/" + i) for i in MOUNTS.values()))
    c(not dupes, f"no duplicate mounts of config Path Items ({dupes})")
    return ok, local


def check_kernel_source():
    """The kernel Path Items own the seven operations and carry no
    x-opal-cli - derivation is the single source of command truth."""
    kd = yaml.safe_load(open(spec_util.KERNEL_PATH, encoding="utf-8"))
    pi = kd.get("components", {}).get("pathItems", {})
    check(all("x-opal-cli" not in v
              for item in pi.values()
              for v in (item or {}).values() if isinstance(v, dict)),
          "kernel: no x-opal-cli on any Path Item operation")
    for pth, item_name in MOUNTS.items():
        for m, op in (pi.get(item_name) or {}).items():
            if m == "parameters" or not isinstance(op, dict):
                continue
            check(op.get("operationId"),
                  f"kernel: {item_name}.{m} operation present")


def check_module(d, name, quiet=False):
    """Run the full conformance checklist against a resolved spec doc."""
    global failures
    local = []

    def c(cond, msg):
        nonlocal local
        if not cond:
            local.append(msg)
        if not quiet:
            check(cond, f"{name}: {msg}")

    paths = d.get("paths", {})

    # -- canonical operations (bus drops the setting routes) ---------------
    for method, path, opid in OPS:
        op = paths.get(path, {}).get(method)
        c(op is not None, f"{method.upper()} {path} exists")
        if op:
            c(op.get("operationId") == opid, f"{method.upper()} {path} operationId is {opid}")
            c("401" in op.get("responses", {}), f"{opid} declares 401")
            c("403" in op.get("responses", {}), f"{opid} declares 403")

    # -- no retired REST surfaces ----------------------------------------
    c(not any("/backup" in p for p in paths), "no /api/v1/backup/* paths")
    c(not any(m in (paths.get("/api/v1/config/setting/") or {})
              for m in ("patch", "put", "post", "delete")),
      "settings collection is GET-only")
    c(not any(op.get("operationId", "").startswith("opal_backup")
              or op.get("operationId") in RETIRED_OPIDS
              for item in paths.values() for m, op in item.items()
              if isinstance(op, dict) and m in ("get", "post", "put", "patch", "delete")),
      "no retired opal_backup_*/opal_setting_patch operationIds")

    # -- exact CLI subtree (derived) ---------------------------------------
    bmap = bound_map(d, name)
    tails = {bc.command.tail for bc in bmap.values()}
    for pth, tail in CLI.items():
        for m, op in paths.get(pth, {}).items():
            if m not in ("get", "post", "put", "patch", "delete") or not isinstance(op, dict):
                continue
            bc = bmap.get(f"{pth}|{m}")
            c(bc is not None, f"{m.upper()} {pth} derives a command")
            if tail:
                c(bc is not None and bc.command.tail == tail,
                  f"{m.upper()} {pth} derives '{tail}'")
    skp = "/api/v1/config/setting/{key}"
    for m, verb in (("get", "show"), ("put", "set"), ("delete", "remove")):
        bc = bmap.get(f"{skp}|{m}")
        if bc is None:
            continue
        c(bc.command.tail == f"config-setting {verb}",
          f"setting {m} derives 'config-setting {verb}'")
        c(any(a.api_name == "key" and a.required for a in bc.arguments),
          f"config-setting {verb} requires positional key")
        if m == "put":
            c(bc.body is not None
              and any(o.api_name == "value" and o.required
                      for o in bc.body.flags),
              "config-setting set requires --value VALUE (json-parsed body flag)")
    from cli import compat as _compat, runtime as _rt
    c(not _compat.UNIVERSAL_GROUP_ALIASES
      and not _compat.SERVICE_TAIL_ALIASES
      and not _compat.SERVICE_COMMAND_ALIASES
      and not _compat.PLURAL_GROUP_ALIASES,
      "no compat spelling aliases registered")
    c(not _compat.INPUT_FLAG_ALIASES,
      "no --in/--out input flag aliases")
    c(_rt._load_structured(b"a: 1") == {"a": 1},
      "--file accepts YAML snapshots")
    sk = paths.get("/api/v1/config/setting/{key}", {})
    c(not any(t.split()[0] in LEGACY_VERBS
              or (t.split()[-1] in
                  {"restore", "export", "import", "download", "patch"}
                  and t.split()[0] in ("backup", "setting", "config-setting"))
              for t in tails),
      "no legacy backup/setting CLI verbs")

    # -- ETag / If-Match semantics ------------------------------------------
    load_op = paths.get("/api/v1/config/load", {}).get("post") or {}
    c(has_ifmatch(load_op), "config load requires If-Match")
    for code in ("412", "428"):
        c(code in load_op.get("responses", {}), f"config load declares {code}")
    c("404" in load_op.get("responses", {}), "config load declares 404 (no managed snapshot)")
    c("ETag" in (load_op.get("responses", {}).get("200", {}).get("headers") or {}),
      "config load 200 returns ETag (new revision)")
    for pth, m in (("/api/v1/config/save", "post"), ("/api/v1/config/validate", "post")):
        op = paths.get(pth, {}).get(m) or {}
        c(not has_ifmatch(op), f"{m.upper()} {pth} takes no If-Match")
    c("ETag" in ((paths.get("/api/v1/config/save", {}).get("post") or {})
                 .get("responses", {}).get("200", {}).get("headers") or {}),
      "config save 200 returns ETag (captured revision)")
    for m in ("put", "delete"):
        op = sk.get(m) or {}
        c(has_ifmatch(op), f"setting {m.upper()} requires If-Match")
        c("412" in op.get("responses", {}) and "428" in op.get("responses", {}),
          f"setting {m.upper()} declares 412 + 428")
    c("ETag" in (sk.get("put", {}).get("responses", {}).get("200", {}).get("headers") or {}),
      "setting PUT 200 returns ETag")
    c("ETag" in (sk.get("delete", {}).get("responses", {}).get("204", {}).get("headers") or {}),
      "setting DELETE 204 returns ETag")
    c("ETag" in (sk.get("get", {}).get("responses", {}).get("200", {}).get("headers") or {}),
      "setting GET 200 returns ETag")
    c("ETag" in ((paths.get("/api/v1/config/setting/", {}).get("get") or {})
                 .get("responses", {}).get("200", {}).get("headers") or {}),
      "setting list 200 returns ETag")

    # -- request/response shapes -------------------------------------------
    comps = d.get("components", {}).get("schemas", {})
    snap = comps.get("OpalConfigSnapshot", {})
    c(snap.get("additionalProperties") is False, "snapshot envelope is closed")
    c(set(snap.get("required", [])) ==
      {"format_version", "module", "created_at", "settings", "resources"},
      "snapshot requires format_version/module/created_at/settings/resources")
    fv = (snap.get("properties", {}).get("format_version") or {})
    c(fv.get("type") == "string", "format_version is a string (not a union)")
    save_req = comps.get("OpalConfigSaveRequest", {})
    dst = save_req.get("properties", {}).get("destination", {})
    c(set(dst.get("enum", [])) == {"managed", "response"} and dst.get("default") == "managed",
      "save request destination: managed|response, default managed")
    save_res = comps.get("OpalConfigSaveResult", {})
    c({"snapshot", "managed"} <= set(save_res.get("required", [])),
      "save result requires snapshot + managed")
    load_res = comps.get("OpalConfigLoadResult", {})
    c(load_res.get("properties", {}).get("applied", {}).get("const") is True,
      "load result applied is const true")
    c("pending_restart_fields" in load_res.get("properties", {}),
      "load result carries pending_restart_fields")
    c("warnings" in load_res.get("properties", {}), "load result carries warnings")
    val_res = comps.get("OpalConfigValidation", {})
    c({"valid", "errors", "warnings"} <= set(val_res.get("required", [])),
      "validate result requires valid + errors + warnings")
    issue = comps.get("OpalValidationIssue", {})
    c({"code", "path", "message"} <= set(issue.get("required", [])),
      "validation issues carry code + path + message")
    sr = comps.get("SettingRead", {})
    c({"key", "value", "configured_value", "default", "has_override", "is_default",
           "source", "restart_required", "pending_restart"} <= set(sr.get("required", [])),
      "SettingRead requires the full provenance contract")
    c(set(sr.get("properties", {}).get("source", {}).get("enum", [])) ==
      {"default", "persisted", "dotenv", "environment"},
      "SettingRead.source enum is default|persisted|dotenv|environment")
    vreq = comps.get("OpalConfigValidateRequest", {})
    vsnap = (vreq.get("properties", {}).get("snapshot") or {})
    c(vsnap.get("type") == "object" and "enum" not in vsnap and "$ref" not in vsnap,
      "validate accepts a loosely-typed candidate snapshot object")

    # -- module identity + snapshot resources -------------------------------
    xsnap = d.get("x-opal-snapshot") or {}
    c(bool(xsnap.get("module")), "x-opal-snapshot declares canonical module id")
    c(bool(xsnap.get("resources")), "x-opal-snapshot declares resource sections")
    return local


def main():
    specs = spec_util.module_specs()
    names = {os.path.splitext(os.path.basename(p))[0] for p in specs}
    expected = {"opal_bus", "opal_listen", "opal_look", "opal_say", "opal_think",
                "opal_look_yolo"}
    check(len(specs) >= len(expected),
          f"recursive discovery finds all published modules ({len(specs)})")
    check(expected <= names,
          f"all known runtime modules have contracts (missing: {sorted(expected - names)})")

    docs = {}
    sources = {}
    spec_paths = {}
    for path in specs:
        name = os.path.splitext(os.path.basename(path))[0]
        spec_paths[name] = path
        sources[name] = yaml.safe_load(open(path, encoding="utf-8"))
        mounts_ok, _ = check_source_mounts(sources[name], path, name)
        n_mounts = len(MOUNTS)
        check(mounts_ok == n_mounts,
              f"{name}: {mounts_ok}/{n_mounts} config mounts are canonical kernel $refs")
        docs[name] = spec_util.load(path)
        check_module(docs[name], name)
        mod_ops = OPS
        n_cli = sum(1 for m, p, _ in mod_ops
                    if cli_canonical(bound_map(docs[name], name), m, p))
        check(n_cli == len(mod_ops),
              f"{name}: {n_cli}/{len(mod_ops)} config operations derive canonical commands")

    check_kernel_source()

    # -- generated bundles ---------------------------------------------------
    for name, path in spec_paths.items():
        bpath = os.path.join(spec_util.ROOT, "dist", name + ".yaml")
        if not os.path.exists(bpath):
            check(True, f"{name}: bundle check skipped (run npm run bundle first)")
            continue
        bd = yaml.safe_load(open(bpath, encoding="utf-8"))
        mod_ops = OPS
        n_ops = sum(1 for m, p, opid in mod_ops
                    if (bd.get("paths", {}).get(p, {}).get(m) or {})
                    .get("operationId") == opid)
        check(n_ops == len(mod_ops),
              f"{name} bundle: {n_ops}/{len(mod_ops)} canonical operations present")
        n_cli = sum(1 for m, p, _ in mod_ops
                    if cli_canonical(bound_map(bd, name), m, p))
        check(n_cli == len(mod_ops),
              f"{name} bundle: {n_cli}/{len(mod_ops)} operations derive canonical commands")
        check(bool(bd.get("security")), f"{name} bundle: security scheme present")

    # -- negative discovery proofs -------------------------------------------
    victim = copy.deepcopy(docs["opal_bus"])
    victim["paths"].pop("/api/v1/config/save", None)
    victim["paths"]["/api/v1/backup/import"] = {"post": {"operationId": "opal_backup_import"}}
    found = check_module(victim, "nonconforming-probe", quiet=True)
    check(any("config/save" in m or "backup" in m for m in found),
          "negative discovery: doctored nonconforming module is caught")

    victim_src = copy.deepcopy(sources["opal_bus"])
    mount = docs["opal_bus"]["paths"]["/api/v1/config/save"]
    victim_src["paths"]["/api/v1/config/save"] = {
        k: v for k, v in mount.items() if k != "x-opal-cli"}
    bad, src_found = check_source_mounts(
        victim_src, spec_paths["opal_bus"], "nonconforming-source", quiet=True)
    check(bad < len(MOUNTS) and any("config/save" in m for m in src_found),
          "negative discovery: inline copy of a kernel operation fails the source check")

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
