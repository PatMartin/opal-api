"""Final migration audit (step 10).

Suite-level invariants enforced from here on:
- every supported REST operation in every published spec derives
  exactly one unique canonical CLI command (coverage + uniqueness)
- derivation runs with zero x-opal-cli dependency (specs carry none)
- kernel-mounted operations derive identically on every module
- every command binds its arguments/options/body (no unbound surface)
- derivation is deterministic (stable ordering, no nondeterminism)
- compat aliases resolve to registered commands and never shadow
- ACCEPTANCE: a new well-formed operation yields a valid, invocable
  CLI command with no mapping code
"""
import copy
import os
import sys

from typer.testing import CliRunner

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import spec_util  # noqa: E402
from cli import derive as D, bind as B, compat, runtime, openapi  # noqa: E402

failures = 0


def check(ok, name, detail=""):
    global failures
    print(("PASS" if ok else "FAIL"), name, detail if detail else "")
    failures += 0 if ok else 1


def main():
    sys.stdout.reconfigure(errors="replace")
    specs = {}
    for p in spec_util.module_specs():
        stem = os.path.splitext(os.path.basename(p))[0]
        specs[stem] = spec_util.load(p)

    # 1. coverage + uniqueness + determinism + kernel consistency ------
    total = 0
    kernel_tails = {}
    for stem, spec in specs.items():
        dv = D.derive(spec, stem=stem)
        total += len(dv.commands)
        check(len(dv.commands)
              == sum(1 for _ in openapi.operations(spec)),
              f"{stem}: one command per operation", str(len(dv.commands)))
        check(not dv.underived and not dv.collisions,
              f"{stem}: zero underived + zero collisions")
        tails = [c.tail for c in dv.commands]
        check(len(set(tails)) == len(tails),
              f"{stem}: canonical tails unique")
        dv2 = D.derive(spec, stem=stem)
        check([c.tail for c in dv2.commands] == tails,
              f"{stem}: derivation deterministic")
        for c in dv.commands:
            if c.operation_id and c.operation_id.startswith("opal_") \
                    and c.path in ("/api/v1/health/", "/api/v1/setting/",
                                   "/api/v1/config/save",
                                   "/api/v1/service/log"):
                kernel_tails.setdefault(
                    (c.path, c.method, c.operation_id), set()).add(c.tail)
    check(total == 263, "all 263 module operations derive",
          str(total))
    bad = {k: v for k, v in kernel_tails.items() if len(v) > 1}
    check(not bad, "kernel-mounted ops derive identically everywhere",
          str(bad))

    # 2. zero x-opal-cli dependency ------------------------------------
    for stem, spec in specs.items():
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
        check(not found, f"{stem}: no x-opal-cli keys", str(found[:3]))

    # 3. binding coverage ----------------------------------------------
    unbound = []
    for stem, spec in specs.items():
        dv = D.derive(spec, stem=stem)
        bound, collisions = B.bind_all(dv, spec)
        check(len(bound) == len(dv.commands),
              f"{stem}: every command binds")
        check(not collisions, f"{stem}: no flag collisions",
              str(collisions[:3]))
        for bc in bound:
            if [a.api_name for a in bc.arguments] \
                    != bc.command.path_params:
                unbound.append((stem, bc.command.tail))
    check(not unbound, "every path param is a positional arg",
          str(unbound[:4]))

    # 4. compat aliases --------------------------------------------------
    for stem, spec in specs.items():
        dv = D.derive(spec, stem=stem)
        bound = B.bind_all(dv, spec)[0]
        aliases = compat.resolve_aliases(bound, dv.token)
        canonical = {bc.command.tail for bc in bound}
        check(all(a not in canonical for a, _ in aliases),
              f"{stem}: aliases never shadow canonical tails")

    # 5. runtime app builds for every service ----------------------------
    runner = CliRunner()
    for stem, spec in specs.items():
        dv = D.derive(spec, stem=stem)
        bound = B.bind_all(dv, spec)[0]
        app = runtime.build_app(bound, name=dv.token, token=dv.token,
                                transport=lambda r: {"status": 200,
                                                     "body": b"{}"})
        r = runner.invoke(app, ["--help"])
        check(r.exit_code == 0 and "Commands" in r.output,
              f"{stem}: app builds + help renders", str(r.exit_code))

    # 6. ACCEPTANCE: new well-formed operation -> valid CLI, no mapping -
    synth = copy.deepcopy(specs["opal_look"])
    synth["paths"]["/api/v1/widget/{widget_id}/rename"] = {
        "post": {
            "operationId": "opal_look_widget_rename",
            "parameters": [
                {"name": "widget_id", "in": "path", "required": True,
                 "schema": {"type": "string"}},
                {"name": "dry_run", "in": "query", "required": False,
                 "schema": {"type": "boolean"}}],
            "requestBody": {"required": True, "content": {
                "application/json": {"schema": {
                    "type": "object",
                    "properties": {"new_name": {"type": "string"}},
                    "required": ["new_name"]}}}},
            "responses": {"200": {"description": "ok"}}}}
    dv = D.derive(synth, stem="opal_look")
    cmd = [c for c in dv.commands
           if c.path == "/api/v1/widget/{widget_id}/rename"]
    check(len(cmd) == 1 and cmd[0].tail == "widget rename",
          "new op derives 'widget rename'",
          cmd[0].tail if cmd else "none")
    bound = B.bind_all(dv, synth)[0]
    bc = [b for b in bound
          if b.command.path == "/api/v1/widget/{widget_id}/rename"][0]
    check([a.api_name for a in bc.arguments] == ["widget_id"]
          and any(o.api_name == "dry_run" for o in bc.options)
          and any(o.api_name == "new_name" and o.required
                  for o in bc.body.flags),
          "new op binds positional + query + required body flag")
    reqs = []

    def t(req):
        reqs.append(req)
        return {"status": 200, "body": b'{"renamed": true}'}
    app = runtime.build_app(bound, name="look", token="look",
                            transport=t)
    r = runner.invoke(
        app, ["widget", "rename", "w1", "--new-name", "x",
              "--dry-run"])
    check(r.exit_code == 0 and reqs
          and reqs[0]["path"] == "/api/v1/widget/w1/rename"
          and reqs[0]["query"].get("dry_run") == "true"
          and reqs[0]["body"] == b'{"new_name": "x"}',
          "new op invocable end-to-end with zero mapping code",
          f"exit={r.exit_code} req={reqs[:1]}")

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
