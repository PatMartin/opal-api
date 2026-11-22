"""Old-vs-new CLI comparison (migration step 7, read-only).

For every operation with a baseline `x-opal-cli` descriptor, compares
the derived command + bindings against the baseline:

- canonical spelling (derived tail vs baseline parent/group/command)
- per-input coverage: every baseline binds target classified by how
  the derived model expresses it
- requiredness / default / flag-spelling fidelity

Classification taxonomy:
  exact                      canonical identical; every baseline input
                             covered by a same-name derived input
  cosmetic                   canonical differs only by plural
  intentional-simplification canonical identical; coverage complete but
                             input style changed (path-param option ->
                             positional, complex prop -> body input,
                             local_in/out convenience not derived)
  breaking                   canonical differs (user-visible rename);
                             needs preservation/alias decision
  missing                    baseline option target not expressible
  unbound                    no baseline descriptor (new surface)

Aliases and doc-only spellings are recorded as preservation
candidates, never as derivation failures.
"""
import json
import os


def _singular(tok):
    return tok[:-1] if tok.endswith("s") and len(tok) > 1 else tok


def _canon_verdict(derived_tail, base):
    if not base:
        return "unbound", None
    canon = " ".join(t for t in (base.get("parent"), base.get("group"),
                                 base.get("command")) if t)
    if canon == derived_tail:
        return "exact", canon
    dt = derived_tail.split()
    ct = canon.split()
    if len(dt) == len(ct) and all(_singular(a) == _singular(b)
                                  for a, b in zip(dt, ct)):
        return "cosmetic", canon
    return "breaking", canon


def _input_verdicts(bc, base_options):
    args = {a.api_name: a for a in bc.arguments}
    opts = {o.api_name: o for o in bc.options}
    bflags = {}
    bcomplex = set()
    if bc.body:
        bflags = {o.api_name: o for o in bc.body.flags}
        bcomplex = set(bc.body.complex_props)
    rows = []
    for o in base_options:
        flag = o.get("flag")
        b = o.get("binds") or {}
        kind = b.get("kind")
        target = str(b.get("target") or "")
        head = target.split(".", 1)[0]
        row = {"flag": flag, "kind": kind, "target": target,
               "required": bool(o.get("required"))}
        if kind in ("local_in", "local_out"):
            row["verdict"] = "local-convenience"
            rows.append(row)
            continue
        if kind == "path" and target in args:
            row["verdict"] = "style" if flag else "exact"
            row["style"] = "option->positional" if flag else "positional"
            rows.append(row)
            continue
        if kind in ("query", "header") and target in opts:
            d = opts[target]
            same = d.flag == flag
            row["verdict"] = "exact" if same else "renamed-flag"
            row["derived_flag"] = d.flag
            row["required_match"] = d.required == row["required"]
            rows.append(row)
            continue
        if kind == "body":
            if head in bflags:
                d = bflags[head]
                row["verdict"] = "exact" if d.flag == flag \
                    else "renamed-flag"
                row["derived_flag"] = d.flag
                row["required_match"] = \
                    (not d.required) or row["required"]
            elif head in bcomplex:
                row["verdict"] = "style"
                row["style"] = "complex-prop->body-input"
            elif bc.body is None:
                row["verdict"] = "missing"
            else:
                row["verdict"] = "missing"
            rows.append(row)
            continue
        if kind == "path" and target not in args:
            row["verdict"] = "missing"
            rows.append(row)
            continue
        row["verdict"] = "missing"
        rows.append(row)
    return rows


_VERDICT_RANK = {"missing": 5, "breaking": 4, "ambiguous": 3,
                 "cosmetic": 2, "intentional-simplification": 1,
                 "exact": 0, "unbound": -1}


def compare_command(bc, baseline_op):
    base = (baseline_op or {}).get("cli")
    verdict, canon = _canon_verdict(bc.command.tail, base)
    rows = _input_verdicts(bc, (base or {}).get("options") or [])
    if verdict in ("exact", "cosmetic"):
        styles = {r["verdict"] for r in rows}
        if "missing" in styles:
            verdict = "missing"
        elif styles - {"exact"}:
            verdict = "intentional-simplification"
    return {
        "path": bc.command.path, "method": bc.command.method,
        "operationId": bc.command.operation_id,
        "derived": bc.command.tail, "baseline": canon,
        "verdict": verdict, "inputs": rows,
        "aliases": (base or {}).get("aliases") or [],
    }


def compare_service(bound, baseline_ops):
    """baseline_ops: {path|method -> baseline record with 'cli'}."""
    out = []
    for bc in bound:
        key = f"{bc.command.path}|{bc.command.method}"
        out.append(compare_command(bc, baseline_ops.get(key)))
    return out


def scorecard(results):
    card = {}
    for r in results:
        card[r["verdict"]] = card.get(r["verdict"], 0) + 1
    return card


def load_baseline(path):
    b = json.load(open(path, encoding="utf-8"))
    ops = {}
    for s in b["services"]:
        for r in s["operations"]:
            ops[(s["service"], f"{r['path']}|{r['method']}")] = r
    return ops


def compare_all(specs, baseline_path):
    """specs: {stem: resolved_spec}. Returns
    {stem: {'results': [...], 'scorecard': {...}}}."""
    try:
        from . import derive as _d, bind as _b
    except ImportError:
        from cli import derive as _d, bind as _b
    bops = load_baseline(baseline_path)
    out = {}
    for stem, spec in specs.items():
        dv = _d.derive(spec, stem=stem)
        bound = _b.bind_all(dv, spec)[0]
        base_ops = {}
        for (s, key), v in bops.items():
            if s == stem:
                base_ops[key] = v
        results = compare_service(bound, base_ops)
        out[stem] = {"results": results, "scorecard": scorecard(results)}
    return out


def write_report(out, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    json.dump(out, open(os.path.join(out_dir, "compare.json"), "w",
                      encoding="utf-8"), indent=1)
    lines = ["# Step 7 — old vs new CLI comparison\n"]
    order = {"breaking": 0, "missing": 1, "ambiguous": 2, "cosmetic": 3,
             "intentional-simplification": 4, "exact": 5, "unbound": 6}
    for stem, block in out.items():
        lines.append(f"\n## {stem} — {block['scorecard']}\n")
        rows = sorted(block["results"],
                      key=lambda r: order.get(r["verdict"], 9))
        for r in rows:
            if r["verdict"] in ("exact", "unbound"):
                continue
            lines.append(f"- **{r['verdict']}** `{r['derived']}`"
                         + (f" (baseline `{r['baseline']}`)"
                            if r["baseline"] else ""))
            for i in r["inputs"]:
                if i["verdict"] not in ("exact",):
                    lines.append(
                        f"  - `{i['flag']}` {i['kind']}:{i['target']} -> "
                        f"{i['verdict']}"
                        + (f" ({i.get('style','')})" if i.get("style")
                           else ""))
            if r["aliases"]:
                lines.append(f"  - aliases: {r['aliases']}")
    open(os.path.join(out_dir, "compare.md"), "w",
         encoding="utf-8").write("\n".join(lines))


if __name__ == "__main__":
    import sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(root, "tests"))
    sys.path.insert(0, root)
    import spec_util
    specs = {os.path.splitext(os.path.basename(p))[0]: spec_util.load(p)
             for p in spec_util.module_specs()}
    res = compare_all(
        specs, os.path.join(root, "resources", "prompts", "migrations",
                            "opal-cli-migration", "baseline",
                            "baseline.json"))
    write_report(res, os.path.join(root, "resources", "prompts",
                                   "migrations", "opal-cli-migration",
                                   "baseline"))
    for stem, block in res.items():
        print(stem, block["scorecard"])
