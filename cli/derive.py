"""Deterministic CLI command derivation from standard OpenAPI 3.1.

Implements docs/cli-migration/rules.md: resource hierarchy from paths,
semantic action from operationId (HTTP method is a last-resort fallback
only), no x-opal-cli, no per-service tables.

Grammar: `opal <service> [group] <command>` — `parent` is never derived
(preserved spellings such as `config setting` are compat-layer aliases,
not derivation output).
"""
import re
from dataclasses import dataclass, field

from . import openapi

METHODS = openapi.METHODS

VERBS = {"create": "add", "get": "show", "patch": "update",
         "put": "set", "delete": "remove"}
GENERIC = {"list", "show", "add", "set", "update", "remove"}
HTTP_FALLBACK = {("coll", "get"): "list", ("item", "get"): "show",
                 ("any", "post"): "add", ("any", "put"): "set",
                 ("any", "patch"): "update", ("any", "delete"): "remove"}

_API_PREFIX = re.compile(r"^/api/v(\d+)(/.*)?$")


def kebab(name):
    return name.replace("_", "-")


def norm_verb(tok):
    return VERBS.get(tok, tok)


def segments(path):
    """(api_version, [segments]) or (None, None) for nonstandard paths."""
    m = _API_PREFIX.match(path)
    if not m:
        return None, None
    rest = (m.group(2) or "").strip("/")
    return m.group(1), (rest.split("/") if rest else [])


def is_param(seg):
    return seg.startswith("{") and seg.endswith("}")


def service_token(spec, stem):
    """CLI service token: compartment minus 'opal-' (opal_look_yolo ->
    look-yolo), else the spec file stem."""
    comp = (spec.get("x-opal-profile-namespace") or {}).get("compartment")
    if comp and comp.startswith("opal-"):
        return comp[len("opal-"):]
    return stem


@dataclass
class Command:
    path: str
    method: str
    operation_id: str
    api_version: str
    group: str            # None for a top-level command
    command: str
    path_params: list
    flags: list = field(default_factory=list)

    @property
    def tail(self):
        return " ".join(t for t in (self.group, self.command) if t)

    def spelling(self, token):
        return " ".join(["opal", token, self.tail])


@dataclass
class Derivation:
    service: str
    token: str
    commands: list        # [Command]
    collisions: dict      # tail -> [Command]
    underived: list       # [Command] with command None


def derive(spec, *, stem):
    """Derive the command tree for a resolved spec. Every operation yields
    a Command; anything that cannot derive a command lands in
    `underived`, and duplicate (group, command) pairs land in
    `collisions` — never silently resolved."""
    token = service_token(spec, stem)
    stem_words = set(stem.split("_")) | {"opal"}

    all_segs = {}
    for p, item in (spec.get("paths") or {}).items():
        if isinstance(item, dict):
            _, segs = segments(p)
            if segs is not None:
                all_segs[p] = segs

    commands = []
    for p, m, item, op in openapi.operations(spec):
        ver, segs = segments(p)
        flags = []
        if segs is None:
            commands.append(Command(p, m, op.get("operationId"), None,
                                    None, None, [],
                                    ["nonstandard path prefix"]))
            continue
        names = [s for s in segs if not is_param(s)]
        params = [s[1:-1] for s in segs if is_param(s)]

        # trailing action word: last name-seg, no '{param}' child path
        # continues it, and it follows a param or a >=2-name run
        action_word = None
        if segs and not is_param(segs[-1]):
            has_param_child = any(
                len(o) > len(segs) and o[:len(segs)] == segs
                and is_param(o[len(segs)])
                for q, o in all_segs.items() if q != p)
            run = 1
            for s in reversed(segs[:-1]):
                if is_param(s):
                    break
                run += 1
            if not has_param_child and (len(segs) > 1
                                        and is_param(segs[-2]) or run >= 2):
                action_word = kebab(segs[-1])

        group_segs = names[:-1] if action_word else names
        group = "-".join(kebab(s) for s in group_segs) or None
        group_words = {w for s in group_segs for w in s.split("_")}
        plurals = group_words | {w + "s" for w in group_words} \
            | {w + "es" for w in group_words}
        drop = stem_words | plurals

        opid = op.get("operationId") or ""
        raw = [t for t in opid.split("_") if t]
        if any(t in stem_words - {"opal"} and t not in plurals
               for t in raw):
            flags.append("stem-strip")
        rem = [t for t in raw if t not in drop]
        if not opid:
            flags.append("no-operationId")
        while len(rem) > 1 and norm_verb(rem[0]) in GENERIC:
            flags.append("generic-trim")
            rem.pop(0)
        while len(rem) > 1 and norm_verb(rem[-1]) in GENERIC:
            flags.append("generic-trim")
            rem.pop()

        cmd = None
        if rem:
            cmd = "-".join([norm_verb(rem[0])]
                           + [kebab(t) for t in rem[1:]])
        if not cmd and action_word:
            cmd = action_word
            flags.append("action-word-fallback")
        if not cmd and len(names) == 1:
            group, cmd = None, kebab(names[0])
            flags.append("top-level-collapse")
        if not cmd:
            kind = "item" if params else "coll"
            cmd = (HTTP_FALLBACK.get((kind, m))
                   or HTTP_FALLBACK.get(("any", m)))
            flags.append("http-fallback")
        if len(segs) > 2 and not any(is_param(s) for s in segs):
            flags.append("deep-namespace")

        commands.append(Command(p, m, opid or None, ver, group, cmd,
                                params, flags))

    collisions = {}
    seen = {}
    for c in commands:
        if not c.command:
            continue
        key = c.tail
        if key in seen:
            collisions.setdefault(key, [seen[key]]).append(c)
            c.flags.append("collision")
            seen[key].flags.append("collision")
        else:
            seen[key] = c
    underived = [c for c in commands if not c.command]
    return Derivation(stem, token, commands, collisions, underived)


def sorted_commands(commands):
    """Stable ordering: group name, then command, then method."""
    return sorted(commands,
                  key=lambda c: (c.group or "", c.command or "", c.method))
