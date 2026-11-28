"""Argument/option derivation coverage (migration step 5).

Every derived command must bind its REST surface: path params as
positional args, query/header params as options, scalar body props as
flags, complex bodies via --json/file/stdin input. Baseline x-opal-cli
binds (path/query/header/body kinds) must be covered by a derived input
of the same API name; local_in/out conveniences are compat-layer scope.
Collisions must be detected and disambiguated, never silent.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import spec_util  # noqa: E402
from cli import derive as D, bind as B, openapi  # noqa: E402

failures = 0


def check(ok, name, detail=""):
    global failures
    print(("PASS" if ok else "FAIL"), name, detail if detail else "")
    failures += 0 if ok else 1


def _baseline_binds(stem):
    """(path, method) -> [(kind, target)] binds from the step-1 baseline
    file, when present."""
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
            binds = []
            for opt in (r.get("cli") or {}).get("options") or []:
                bd = opt.get("binds") or {}
                if bd.get("kind") in ("local_in", "local_out"):
                    continue
                binds.append((bd.get("kind"),
                              str(bd.get("target") or "")))
            out[(r["path"], r["method"])] = binds
    return out


def flag_map(bc):
    return {o.flag: o for o in bc.options + (bc.body.flags if bc.body
                                           else [])}


def main():
    total_bound = 0
    total_collisions = 0
    for path in spec_util.module_specs():
        stem = os.path.splitext(os.path.basename(path))[0]
        spec = spec_util.load(path)
        dv = D.derive(spec, stem=stem)
        bound, collisions = B.bind_all(dv, spec)
        total_collisions += len(collisions)
        ops = {f"{c.path}|{c.method}": c for c in dv.commands}
        total_bound += len(bound)
        check(len(bound) == len(dv.commands),
              f"{stem}: every command binds ({len(bound)})")
        check(all(o.collision or o.flag.startswith("--")
                  for bc in bound for o in bc.options),
              f"{stem}: option flags well-formed")
        dup = []
        for bc in bound:
            flags = [o.flag for o in bc.options
                     + (bc.body.flags if bc.body else [])]
            dup += [f for f in flags if flags.count(f) > 1]
        check(not dup, f"{stem}: post-disambiguation flags unique",
              str(dup[:4]))

        by_key = {}
        for bc in bound:
            by_key[f"{bc.command.path}|{bc.command.method}"] = bc
            # every path param -> positional arg, in order
            check([a.api_name for a in bc.arguments]
                  == bc.command.path_params,
                  f"{stem}: {bc.command.tail} positional args match "
                  f"path params", str([a.api_name for a in bc.arguments]))
            check(all(a.required and a.cli_name == B.kebab(a.api_name)
                      for a in bc.arguments),
                  f"{stem}: {bc.command.tail} args kebab + required")

        # baseline binds coverage: every binds target is expressible
        # (skipped when the migration baseline file is absent)
        btails = _baseline_binds(stem)
        if btails is None:
            print(f"     skip {stem}: baseline.json absent - "
                  "binds-coverage check skipped")
        else:
            uncovered = []
            for (p, m), binds in btails.items():
                bc = by_key[f"{p}|{m}"]
                api_inputs = ({a.api_name for a in bc.arguments}
                              | {o.api_name for o in bc.options}
                              | ({o.api_name for o in bc.body.flags}
                                 | set(bc.body.complex_props)
                                 | set(bc.body.required_props)
                                 if bc.body else set()))
                for kind, tgt in binds:
                    head = tgt.split(".", 1)[0]
                    if kind == "body":
                        if bc.body is None or head not in api_inputs:
                            uncovered.append(
                                f"{m.upper()} {p} body:{tgt}")
                    elif tgt not in api_inputs:
                        uncovered.append(
                            f"{m.upper()} {p} {kind}:{tgt}")
            check(not uncovered, f"{stem}: baseline binds covered by "
                  "derived inputs", str(uncovered[:4]))

    check(total_bound == 207, "all 207 commands bound", str(total_bound))
    check(total_collisions == 0, "zero flag collisions in corpus",
          str(total_collisions))

    # ---- spot checks ----
    look = spec_util.load(os.path.join(ROOT, "openapi", "opal_look.yaml"))
    dv = D.derive(look, stem="opal_look")
    bound = {f"{bc.command.path}|{bc.command.method}": bc
             for bc in B.bind_all(dv, look)[0]}

    stream = bound["/api/v1/stream/|post"]
    check(stream.body.mode in ("mixed", "flags"),
          "stream start body expressible", stream.body.mode)
    check(any(a.api_name == "stream_id" for a in
              bound["/api/v1/stream/{stream_id}/stop|post"].arguments),
          "stream_id is positional")

    setting = spec_util.load(
        os.path.join(ROOT, "openapi", "opal_look.yaml"))
    sset = bound["/api/v1/config/setting/{key}|put"]
    check(sset.body.mode == "flags", "setting put body is flags mode",
          sset.body.mode)
    val = [o for o in sset.body.flags if o.api_name == "value"]
    check(val and val[0].required, "setting --value required")
    check(any(a.api_name == "key" for a in sset.arguments),
          "setting key is positional")
    fm = flag_map(bound["/api/v1/config/setting/{key}|put"])
    check("--if-match" in fm and fm["--if-match"].required,
          "If-Match binds as required header option", str(list(fm)))
    check("--x-opal-session-id" in fm
          and fm["--x-opal-session-id"].context,
          "correlation header is context option")

    prof = bound["/api/v1/profile/|post"]
    check(prof.body.mode == "mixed",
          "profile create body is mixed (objects + scalars)",
          prof.body.mode)
    check("shared" in prof.body.complex_props
          and "modules" in prof.body.complex_props,
          "profile shared/modules are complex body props")
    check({f.flag for f in prof.body.flags} >= {"--name"},
          "profile scalar props are flags", str([f.flag for f in prof.body.flags]))

    # enum/numeric/boolean validation metadata survives
    lis = spec_util.load(os.path.join(ROOT, "openapi", "opal_listen.yaml"))
    ld = D.derive(lis, stem="opal_listen")
    lbound = {f"{bc.command.path}|{bc.command.method}": bc
              for bc in B.bind_all(ld, lis)[0]}
    ta = lbound["/api/v1/recognition/test_audio|post"]
    check(ta.body.mode == "file", "test_audio is file-upload mode",
          ta.body.mode)
    prof_patch = lbound["/api/v1/profile/{profile_id}|patch"]
    en = [o for o in prof_patch.body.flags if o.api_name == "is_active"]
    check(en and en[0].dual, "boolean body prop gets --x/--no-x",
          str([o.flag for o in prof_patch.body.flags]))
    ev = spec_util.load(os.path.join(ROOT, "openapi", "opal_bus.yaml"))
    ed = D.derive(ev, stem="opal_bus")
    ebound = {f"{bc.command.path}|{bc.command.method}": bc
              for bc in B.bind_all(ed, ev)[0]}
    lim = [o for o in ebound["/api/v1/event/|get"].options
           if o.api_name == "limit"]
    check(lim and lim[0].type in ("integer", "number"),
          "limit binds as numeric option", str(lim))

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
