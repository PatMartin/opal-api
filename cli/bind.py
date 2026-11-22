"""Argument/option derivation for derived commands (migration step 5).

- path parameters     -> required positional arguments (kebab-case)
- query parameters    -> --kebab-case options
- header parameters   -> --kebab-case options (X-Opal-* are context
                         headers: still listed, flagged context=True)
- JSON request bodies -> scalar properties become flags; complex
                         (object/array) properties force --json/--file/
                         stdin body input; scalar flags remain as
                         convenience overlays ('mixed')
- multipart/binary    -> --file input plus scalar form-field flags
- required/enum/bool/numeric constraints -> validation metadata

CLI spellings are kebab-case; API names are retained on each binding.
Name collisions are detected and deterministically disambiguated by
source prefixing (--query-x, --body-x, --header-x); never silently
dropped.
"""
from dataclasses import dataclass, field

SCALARS = {"string", "integer", "number", "boolean"}
CORRELATION_PREFIX = "X-Opal-"


def kebab(name):
    return name.replace("_", "-")


def prop_type(schema):
    """('scalar'|'complex'|'any', base_type, nullable) for a resolved
    property. 'any' means arbitrary JSON (unconstrained schema or a
    composition spanning complex types): still flag-expressible via
    JSON parsing (`--value '{...}'`)."""
    if not isinstance(schema, dict):
        return "any", None, False
    t = schema.get("type")
    if t is None and ("anyOf" in schema or "oneOf" in schema):
        variants = schema.get("anyOf") or schema.get("oneOf") or []
        types = {v.get("type") for v in variants
                 if isinstance(v, dict)}
        if types - {None} <= SCALARS:
            return "scalar", sorted(types - {None})[0] if types - {
                None} else "string", "null" in types or None in types
        # composition spans complex types -> arbitrary JSON prop
        return "any", None, "null" in types or None in types
    if isinstance(t, list):
        nonnull = [x for x in t if x != "null"]
        if len(nonnull) == 1 and nonnull[0] in SCALARS:
            return "scalar", nonnull[0], True
        return "complex", None, False
    if t is None and not (schema.get("properties")
                          or schema.get("items") or schema.get("enum")):
        return "any", None, False
    if t in SCALARS:
        return "scalar", t, False
    return "complex", t, False


def schema_props(schema):
    props, required = {}, set()
    if not isinstance(schema, dict):
        return props, required
    for sub in schema.get("allOf") or []:
        sp, sr = schema_props(sub)
        props.update(sp)
        required |= sr
    props.update(schema.get("properties") or {})
    required |= set(schema.get("required") or [])
    return props, required


@dataclass
class Argument:
    api_name: str
    cli_name: str
    type: str = "string"
    description: str = ""
    required: bool = True


@dataclass
class Option:
    api_name: str
    flag: str
    kind: str                 # query | header | body | form
    type: str = "string"
    required: bool = False
    default: object = None
    enum: list = None
    minimum: object = None
    maximum: object = None
    pattern: str = None
    nullable: bool = False
    dual: bool = False        # boolean -> --flag/--no-flag
    context: bool = False     # X-Opal-* correlation header
    description: str = ""
    collision: bool = False


@dataclass
class BodyBinding:
    mode: str                 # flags | mixed | json | file | none
    media_type: str = None
    required: bool = False
    flags: list = field(default_factory=list)    # [Option]
    complex_props: list = field(default_factory=list)
    required_props: list = field(default_factory=list)
    file_prop: str = None
    file_required: bool = False


@dataclass
class BoundCommand:
    command: object           # derive.Command
    arguments: list           # [Argument]
    options: list             # [Option]
    body: BodyBinding
    collisions: list = field(default_factory=list)


def _constraints(opt, schema):
    for src, dst in (("enum", "enum"), ("minimum", "minimum"),
                     ("maximum", "maximum"), ("pattern", "pattern"),
                     ("default", "default")):
        if src in schema:
            setattr(opt, dst, schema[src])


def _param_option(p, kind):
    sch = p.get("schema") or {}
    name = p.get("name")
    opt = Option(api_name=name, flag="--" + kebab(str(name).lower()),
                 kind=kind, required=bool(p.get("required")),
                 description=(p.get("description") or "").strip()
                 .split("\n")[0][:120])
    t = sch.get("type")
    opt.type = t if isinstance(t, str) else "string"
    opt.dual = opt.type == "boolean"
    opt.context = kind == "header" and str(name).startswith(
        CORRELATION_PREFIX)
    _constraints(opt, sch)
    return opt


def _deref(node, doc, depth=0):
    """Resolve internal '#/components/...' refs (bundled docs keep
    them; the resolver only inlines when loading files)."""
    while (isinstance(node, dict) and "$ref" in node and depth < 8
           and node["$ref"].startswith("#/")):
        frag = node["$ref"][2:].split("/")
        nxt = doc
        for part in frag:
            nxt = (nxt or {}).get(part)
        if not isinstance(nxt, dict) or nxt is node:
            break
        node, depth = nxt, depth + 1
    return node


def bind(command, item, op, doc=None):
    """Bind a derived Command to arguments/options from its resolved
    Path Item + Operation. `doc` (the containing spec) is used to
    resolve internal '#/components/*' refs left by bundlers."""
    args, opts, collisions = [], [], []
    doc = doc or {}

    params = {}
    for p in (item.get("parameters") or []) + (op.get("parameters") or []):
        p = _deref(p, doc)
        if isinstance(p, dict) and p.get("name"):
            params[(p.get("in"), p.get("name"))] = p

    # path params -> positionals, in path order
    for name in command.path_params:
        p = params.get(("path", name)) or {}
        sch = p.get("schema") or {}
        args.append(Argument(
            api_name=name, cli_name=kebab(name),
            type=sch.get("type") if isinstance(sch.get("type"), str)
            else "string",
            description=(p.get("description") or "").strip()
            .split("\n")[0][:120]))

    for (where, name), p in params.items():
        if where in ("query", "header"):
            opts.append(_param_option(p, where))

    body = _bind_body(op, doc)

    # flag-collision detection + source-prefixed disambiguation.
    # Synthetic input flags (--json/--file/--output) are reserved per
    # body mode; a real param/prop colliding with one is renamed.
    reserved = {"--output"}
    if body and body.mode in ("mixed", "json"):
        reserved |= {"--json", "--file"}
    elif body and body.mode == "file":
        reserved |= {"--file"}
    used = {}
    for o in (opts + (body.flags if body else [])):
        if o.flag in reserved:
            collisions.append(
                f"{o.flag}: reserved input flag; "
                f"{o.kind}:{o.api_name} renamed --{o.kind}-{o.api_name}")
            o.flag = f"--{o.kind}-{o.api_name}"
            o.collision = True
        if o.flag in used:
            prev = used[o.flag]
            if not prev.collision:
                prev.flag = f"--{prev.kind}-{prev.api_name}"
                prev.collision = True
                collisions.append(
                    f"{o.flag}: disambiguated {prev.kind} -> {prev.flag}")
            o.flag = f"--{o.kind}-{o.api_name}"
            o.collision = True
            collisions.append(
                f"{o.flag}: disambiguated {o.kind} -> {o.flag}")
        else:
            used[o.flag] = o
    return BoundCommand(command, args, opts, body, collisions)


def _bind_body(op, doc=None):
    rb = op.get("requestBody")
    if not isinstance(rb, dict) or not rb.get("content"):
        return None
    content = _deref(rb, doc or {})["content"]
    required = bool(rb.get("required"))

    if "multipart/form-data" in content:
        sch = _deref(content["multipart/form-data"].get("schema") or {},
                     doc or {})
        props, req = schema_props(sch)
        body = BodyBinding("file", "multipart/form-data", required,
                           required_props=sorted(req))
        for n, ps in props.items():
            kind, t, nul = prop_type(ps)
            if ((ps.get("format") or "") == "binary"
                    or ps.get("contentMediaType") or n == "file"):
                # binary upload field: served by the synthetic --file
                # body input, not a value flag
                body.file_prop = n
                body.file_required = required and n in req
            elif kind == "scalar":
                o = Option(n, "--" + kebab(n), "form", type=t,
                           required=required and n in req,
                           nullable=nul, dual=t == "boolean")
                _constraints(o, ps)
                body.flags.append(o)
            else:
                body.complex_props.append(n)
        return body

    mt = "application/json" if "application/json" in content \
        else sorted(content)[0]
    if mt != "application/json":
        # ndjson/octet-stream/etc: raw body via file/stdin passthrough
        return BodyBinding("file", mt, required, file_prop="raw")

    sch = _deref(content[mt].get("schema") or {}, doc or {})
    props, req = schema_props(sch)
    flags, complex_props = [], []
    for n, ps in props.items():
        kind, t, nul = prop_type(ps)
        if kind in ("scalar", "any"):
            o = Option(n, "--" + kebab(n), "body",
                       type=t or "json", nullable=nul,
                       dual=t == "boolean")
            _constraints(o, ps)
            flags.append(o)
        else:
            complex_props.append(n)
    if not props:
        return BodyBinding("json", mt, required)
    if complex_props:
        # scalar props stay flag-conveniences (all optional); the whole
        # body is still submittable via --json/--file/stdin
        for o in flags:
            o.required = False
        return BodyBinding("mixed", mt, required, flags, complex_props,
                           sorted(req))
    body_req = required
    for o in flags:
        o.required = body_req and o.api_name in req
    return BodyBinding("flags", mt, required, flags, [], sorted(req))


def bind_all(derivation, spec):
    """Bind every derived Command; returns (bound, collisions) where
    bound is a list of BoundCommand."""
    items = spec.get("paths") or {}
    bound, collisions = [], []
    for c in derivation.commands:
        if not c.command:
            continue
        item = items.get(c.path) or {}
        op = item.get(c.method) or {}
        bc = bind(c, item, op, spec)
        bound.append(bc)
        collisions += [(c.tail, x) for x in bc.collisions]
    return bound, collisions
