"""Load an OPAL OpenAPI spec with $refs fully resolved.

Thin wrapper over cli.openapi.resolve (the reusable resolver) kept so
the test suite and tooling share one entry point for loading the
effective contract a consumer sees: internal/external refs inlined,
kernel Path Items mounted, inherited parameters merged.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import cli.openapi as _openapi  # noqa: E402

KERNEL_PATH = os.path.join(ROOT, "openapi", "shared", "opal_kernel.yaml")

_METHODS = _openapi.METHODS


def load(path):
    """Return the spec at `path` with all $refs resolved."""
    return _openapi.resolve(path)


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
