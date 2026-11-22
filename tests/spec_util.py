"""Load an OPAL OpenAPI spec with $refs fully resolved.

Thin wrapper over cli.openapi.resolve (the reusable resolver): applies
OPAL-specific normalization on top of the generic resolution so tests
assert against the effective contract a consumer sees.

- Path-level `x-opal-cli` per-method maps are hoisted onto the operations
  they describe (module-declared bindings on $ref-mounted Path Items).
- Kernel `modules.<module-key>` binds targets are substituted with the
  receiving module's declared compartment key.
"""
import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import cli.openapi as _openapi  # noqa: E402

KERNEL_PATH = os.path.join(ROOT, "openapi", "shared", "opal_kernel.yaml")

_METHODS = _openapi.METHODS


def _hoist_cli(spec):
    """Module-declared bindings on mounted Path Items may carry per-op
    x-opal-cli metadata as a path-level {method: value} map (an extension
    beside $ref cannot inject into operations defined in another document).
    Kernel-owned Path Items carry per-operation descriptors natively and need
    no hoisting. For the resolved view, copy each map entry onto the operation
    it describes."""
    for item in (spec.get("paths") or {}).values():
        if not isinstance(item, dict):
            continue
        cli = item.get("x-opal-cli")
        if isinstance(cli, dict) and any(m in cli for m in _METHODS):
            for m in _METHODS:
                if m in cli and isinstance(item.get(m), dict):
                    item[m].setdefault("x-opal-cli", cli[m])
    return spec


def _resolve_module_key(spec):
    """Kernel-owned CLI descriptors use `modules.<module-key>` as the binds
    target for `--module FILE`; each receiving module substitutes its own
    compartment key (declared via `x-opal-profile-namespace.compartment`)."""
    comp = (spec.get("x-opal-profile-namespace") or {}).get("compartment")
    if not comp:
        return spec

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if isinstance(v, str) and "<module-key>" in v:
                    node[k] = v.replace("<module-key>", comp)
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for item in (spec.get("paths") or {}).values():
        if isinstance(item, dict):
            for op in item.values():
                if isinstance(op, dict) and "x-opal-cli" in op:
                    walk(op["x-opal-cli"])
    return spec


def load(path):
    """Return the spec at `path` with all $refs resolved, plus OPAL
    normalization: hoisted mount-map CLI bindings and substituted
    <module-key> binds targets."""
    spec = _openapi.resolve(path)
    return _resolve_module_key(_hoist_cli(spec))


def module_specs():
    """All published module contracts: recursive glob under openapi/ minus the
    shared kernel directory and other non-module support files."""
    import glob as _glob
    out = []
    for p in _glob.glob(os.path.join(ROOT, "openapi", "**", "*.yaml"), recursive=True):
        norm = os.path.normpath(p)
        if os.sep + "shared" + os.sep in norm:
            continue
        out.append(norm)
    return sorted(out)


# compatibility: some tools imported the resolver internals from here
load_raw = _openapi.load
resolve = _openapi.resolve
RefError = _openapi.RefError
