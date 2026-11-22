"""Render the derived CLI command tree per module.

Kernel-inherited commands (operations mounted from the shared kernel
Path Items) are colored red; module-native commands are the default
color; compat aliases are cyan; group headers are bold. ANSI colors
are used on TTYs unless --no-color/NO_COLOR; --html writes a
self-contained page for environments without ANSI support.
"""
import os
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, ROOT)
import spec_util  # noqa: E402
from cli import derive as D, compat, bind as B  # noqa: E402

KERNEL_PATH = os.path.join(ROOT, "openapi", "shared", "opal_kernel.yaml")

RED, CYAN, BOLD, DIM, RESET = (
    "\033[31m", "\033[36m", "\033[1m", "\033[2m", "\033[0m")


def kernel_opids():
    doc = yaml.safe_load(open(KERNEL_PATH, encoding="utf-8"))
    ids = set()
    for item in (doc.get("components", {}).get("pathItems") or {}
                 ).values():
        for op in (item or {}).values():
            if isinstance(op, dict) and op.get("operationId"):
                ids.add(op["operationId"])
    return ids


def render_module(stem, spec, kop, color=True):
    dv = D.derive(spec, stem=stem)
    bound = B.bind_all(dv, spec)[0]
    alias_map = compat.resolve_aliases(bound, dv.token)
    alias_of = {a: bc.command.tail for a, bc in alias_map}
    groups = {}
    for c in dv.commands:
        groups.setdefault(c.group, []).append(c)

    def paint(s, code):
        return f"{code}{s}{RESET}" if color else s

    n_ker = sum(1 for c in dv.commands if c.operation_id in kop)
    lines = [
        paint(f"opal {dv.token}", BOLD) +
        paint(f"  ({len(dv.commands)} commands, "
              f"{n_ker} kernel-inherited)", DIM)]
    for group in sorted(groups, key=lambda g: (g is not None, g or "")):
        cmds = sorted(groups[group], key=lambda c: c.command)
        indent = "  " if group else "  "
        if group:
            lines.append(paint(f"  {group}", BOLD))
            indent = "    "
        for c in cmds:
            ker = c.operation_id in kop
            name = paint(c.command, RED) if ker else c.command
            lines.append(f"{indent}{name}"
                         + paint(f"   {c.method} {c.path}", DIM))
        # compat aliases whose tail lives under this group
        prefix = (group + " ") if group else ""
        for a in sorted(alias_of):
            words = a.split()
            in_group = (a.startswith(prefix) and len(words) >= 2) \
                if group else len(words) == 1
            if in_group:
                leaf = a[len(prefix):] if group else a
                lines.append(f"{indent}{paint(leaf, CYAN)}"
                             + paint(f"   alias -> {alias_of[a]}", DIM))
    return lines, len(dv.commands), n_ker


def main(argv):
    color = ("--no-color" not in argv and not os.environ.get("NO_COLOR")
             and "--html" not in argv)
    html = "--html" in argv
    kop = kernel_opids()
    out, totals = [], [0, 0]
    for p in spec_util.module_specs():
        stem = os.path.splitext(os.path.basename(p))[0]
        lines, n, nk = render_module(stem, spec_util.load(p), kop,
                                     color=color and not html)
        totals[0] += n
        totals[1] += nk
        out += lines + [""]
    legend = ("red = kernel-inherited (mounted kernel Path Items), "
              "cyan = compat alias, dim = REST mapping")
    if html:
        body = "\n".join(
            l.replace(RED, '<span class="k">')
            .replace(CYAN, '<span class="a">')
            .replace(BOLD, "<b>").replace(DIM, '<span class="d">')
            .replace(RESET, "</span>").replace("<b>", "<b>")
            .replace("</span></span>", "</span>")
            for l in out)
        body = body.replace("<b>", "<b>").replace("\n", "<br>\n")
        page = ("<!doctype html><meta charset=utf-8><style>"
                "body{font:14px/1.45 Consolas,monospace;background:"
                "#111;color:#ddd;padding:1em}"
                ".k{color:#ff5555}.a{color:#4cc2ff}.d{color:#777}"
                "</style><pre>" + body + "</pre>")
        dest = os.path.join(ROOT, "docs", "cli-migration", "tree.html")
        open(dest, "w", encoding="utf-8").write(page)
        print(dest)
        return
    print("\n".join([legend, ""] + out))
    print(f"{totals[0]} commands total, {totals[1]} kernel-inherited")


if __name__ == "__main__":
    main(sys.argv[1:])
