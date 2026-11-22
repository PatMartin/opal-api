"""Reusable OpenAPI 3.1 loader/resolver for OPAL contracts.

Resolves internal ('#/components/...') and external ('./x.yaml#/...')
$ref references, including kernel Path Items mounted by service specs.
External refs are resolved relative to the document that contains them;
inlined fragments have their inner refs rebased to the document they came
from, so '#/...' and './...' targets stay correct wherever a fragment is
mounted. Components of every externally referenced document are merged
into `components` and file-qualified refs are internalized, mirroring the
bundled (self-contained) document a consumer would see.

Safety: a missing document or JSON-pointer target raises RefError with
context. A reference already on the active resolution stack (a recursive
schema cycle) is left in place as a $ref node — legal in OpenAPI — rather
than silently truncated. `max_depth` remains as a last-resort bound.

Operation identity (path, method, operationId, tags) is untouched by
resolution; callers derive inventories from the resolved `paths`.
"""
import copy
import os

import yaml

METHODS = ("get", "post", "put", "patch", "delete")


class RefError(Exception):
    """Unresolvable $ref: missing document, bad pointer, or over depth."""


def load(path):
    """Parse the YAML document at `path` (no resolution)."""
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _pointer(doc, frag, ref, src_path):
    node = doc
    for part in frag.lstrip("#/").split("/"):
        key = part.replace("~1", "/").replace("~0", "~")
        try:
            node = node[key]
        except (KeyError, TypeError):
            raise RefError(f"{ref!r} in {src_path}: no such pointer {frag!r}")
    return node


def _doc_path(base_path, ref):
    filepart = ref.split("#", 1)[0]
    if not filepart:
        return base_path
    return os.path.normpath(os.path.join(os.path.dirname(base_path),
                                         filepart))


def _rebase(node, base_path):
    """Rewrite refs inside a fragment inlined from `base_path` so they stay
    resolvable in the host document: '#/x' becomes '<base_path>#/x' and
    './rel.yaml#/x' becomes its path-normalized absolute form."""
    if isinstance(node, dict):
        if "$ref" in node and isinstance(node["$ref"], str):
            ref = node["$ref"]
            node = dict(node)
            if ref.startswith("#"):
                node["$ref"] = base_path + ref
            else:
                node["$ref"] = (_doc_path(base_path, ref) + "#"
                                + ref.split("#", 1)[1])
        return {k: _rebase(v, base_path) for k, v in node.items()}
    if isinstance(node, list):
        return [_rebase(v, base_path) for v in node]
    return node


def _deref(node, doc_path, docs, stack, depth, max_depth):
    if depth > max_depth:
        raise RefError(f"{doc_path}: $ref depth exceeds {max_depth} "
                       "(possible non-cyclic explosion)")
    if isinstance(node, dict):
        if "$ref" in node:
            ref = node["$ref"]
            src_path = _doc_path(doc_path, ref)
            frag = ref.split("#", 1)[1] if "#" in ref else ""
            key = (src_path, frag)
            if key in stack:
                # recursive schema cycle: leave the ref intact
                return node
            if src_path not in docs:
                if not os.path.exists(src_path):
                    raise RefError(f"{ref!r} in {doc_path}: "
                                   f"file not found: {src_path}")
                docs[src_path] = load(src_path)
            target = _rebase(copy.deepcopy(
                _pointer(docs[src_path], frag, ref, src_path)), src_path)
            merged = {k: v for k, v in node.items() if k != "$ref"}
            merged.update(target if isinstance(target, dict)
                          else {"value": target})
            return _deref(merged, doc_path, docs, stack + (key,),
                          depth + 1, max_depth)
        return {k: _deref(v, doc_path, docs, stack, depth, max_depth)
                for k, v in node.items()}
    if isinstance(node, list):
        return [_deref(v, doc_path, docs, stack, depth, max_depth)
                for v in node]
    return node


def _internalize(node):
    """Rewrite '<file>#/X' refs to internal '#/X' so the resolved document
    is self-contained (and mutates cleanly to a temp file)."""
    if isinstance(node, dict):
        if "$ref" in node and isinstance(node["$ref"], str) \
                and "#" in node["$ref"]:
            filepart, _, frag = node["$ref"].partition("#")
            if filepart:
                node = dict(node)
                node["$ref"] = "#" + frag
        return {k: _internalize(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_internalize(v) for v in node]
    return node


def resolve(path, *, max_depth=64):
    """Return the spec at `path` with all $refs resolved.

    Components of every externally referenced document are merged into
    `components` and all file-qualified refs are internalized, so the
    result mirrors the bundled document a consumer would see. Raises
    RefError for missing files or pointer targets; leaves legal recursive
    $ref cycles in place.
    """
    ap = os.path.normpath(os.path.abspath(path))
    docs = {ap: load(ap)}
    resolved = _deref(docs[ap], ap, docs, (), 0, max_depth)
    comps = resolved.setdefault("components", {})
    for p, doc in docs.items():
        if p == ap:
            continue
        for kind, entries in (doc.get("components") or {}).items():
            target = comps.setdefault(kind, {})
            for name, val in entries.items():
                target.setdefault(name, copy.deepcopy(val))
    return _internalize(resolved)


def operations(spec):
    """Yield (path, method, item, operation) for every operation in a
    resolved spec, in document order."""
    for p, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for m in METHODS:
            op = item.get(m)
            if isinstance(op, dict):
                yield p, m, item, op
