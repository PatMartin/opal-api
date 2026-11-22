"""Generic Typer registration + REST dispatch (migration step 6).

Turns BoundCommands into a runnable Typer app with no per-operation or
per-service code: positional args, options and body inputs are bound
from the derived model; requests are serialized by media type and sent
through an injectable `transport` callable (urllib-based by default;
tests substitute a mock).

Exit codes: HTTP 2xx -> 0; HTTP error -> status class digit (4xx -> 4,
5xx -> 5) with the response body on stderr; transport failure -> 2.
"""
import inspect
import json
import sys
import uuid
from typing import Optional
from typing_extensions import Annotated

import typer

try:
    from .bind import kebab
except ImportError:
    from cli.bind import kebab

TYPE_MAP = {"string": str, "integer": int, "number": float,
            "boolean": bool, "json": str}
BODY_INPUT_FLAGS = ("--json", "--file")


def _pyname(name):
    import keyword
    n = name.replace("-", "_")
    return n + "_" if keyword.iskeyword(n) else n


def _coerce(o, value):
    """Validate/convert an option value; raises typer.BadParameter."""
    if o.type == "json" and value is not None:
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            try:
                return json.loads(f'"{value}"')
            except json.JSONDecodeError:
                return value
    if o.enum is not None and value is not None and value not in o.enum:
        raise typer.BadParameter(
            f"{o.flag}: {value!r} not in {o.enum}")
    if o.minimum is not None and value is not None \
            and value < o.minimum:
        raise typer.BadParameter(f"{o.flag}: {value} < {o.minimum}")
    if o.maximum is not None and value is not None \
            and value > o.maximum:
        raise typer.BadParameter(f"{o.flag}: {value} > {o.maximum}")
    return value


def _annotation_for(o):
    t = TYPE_MAP.get(o.type, str)
    flags = [o.flag]
    if o.dual:
        flags = [f"{o.flag}/--no-{o.flag[2:]}"]
    if o.required:
        return Annotated[t, typer.Option(*flags, help=o.description)]
    return Annotated[Optional[t],
                     typer.Option(*flags, help=o.description)]


def _make_handler(bc, ctx, group_default=False):
    opts = list(bc.options) + (bc.body.flags if bc.body else [])
    params = []
    if group_default:
        params.append(inspect.Parameter(
            "context", inspect.Parameter.POSITIONAL_OR_KEYWORD,
            annotation=typer.Context))
    params += [inspect.Parameter(
        _pyname(a.cli_name), inspect.Parameter.POSITIONAL_OR_KEYWORD,
        annotation=Annotated[TYPE_MAP.get(a.type, str),
                             typer.Argument(help=a.description)])
        for a in bc.arguments]
    params += [inspect.Parameter(
        _pyname(o.api_name), inspect.Parameter.KEYWORD_ONLY,
        annotation=_annotation_for(o))
        for o in opts if o.required]
    params += [inspect.Parameter(
        _pyname(o.api_name), inspect.Parameter.KEYWORD_ONLY,
        annotation=_annotation_for(o), default=None)
        for o in opts if not o.required]
    if bc.body and bc.body.mode in ("mixed", "json", "flags"):
        params.append(inspect.Parameter(
            "json_body", inspect.Parameter.KEYWORD_ONLY,
            annotation=Annotated[Optional[str], typer.Option(
                "--json", help="Full request body as a JSON string.")],
            default=None))
        for n in (bc.body.complex_props or []):
            params.append(inspect.Parameter(
                _pyname(kebab(n)) + "_file",
                inspect.Parameter.KEYWORD_ONLY,
                annotation=Annotated[Optional[str], typer.Option(
                    f"--{kebab(n)}-file",
                    help=f"JSON file for the '{n}' body property.")],
                default=None))
    if bc.body and bc.body.mode in ("mixed", "json", "file", "flags"):
        freq = bc.body.mode == "file" and bc.body.file_required
        p = inspect.Parameter(
            "body_file", inspect.Parameter.KEYWORD_ONLY,
            annotation=Annotated[str if freq else Optional[str],
                                 typer.Option(
                                     "--file", "--in",
                                     help="Request body file "
                                          "('-' for stdin).")])
        if not freq:
            p = p.replace(default=None)
        params.append(p)
    params.append(inspect.Parameter(
        "output", inspect.Parameter.KEYWORD_ONLY,
        annotation=Annotated[Optional[str], typer.Option(
            "--output", "-o", "--out",
            help="Write response body to a file.")],
        default=None))

    if group_default:
        def handler(context, **kwargs):
            if context.invoked_subcommand is not None:
                return
            return dispatch(bc, kwargs, ctx)
    else:
        def handler(**kwargs):
            return dispatch(bc, kwargs, ctx)
    handler.__signature__ = inspect.Signature(params)
    handler.__name__ = _pyname(
        f"{bc.command.method}_{bc.command.operation_id or bc.command.command}")
    handler.__doc__ = bc.command.operation_id
    return handler


def _read_body_file(path):
    if path == "-":
        return sys.stdin.buffer.read()
    with open(path, "rb") as f:
        return f.read()


def _load_structured(raw):
    """JSON by contract; YAML accepted as a client-side convenience for
    snapshot/document files (baseline --in semantics)."""
    text = raw.decode() if isinstance(raw, bytes) else raw
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        import yaml
        return yaml.safe_load(text)


def _build_body(bc, kwargs):
    body = bc.body
    if body is None:
        return None, None
    base = {}
    raw = None
    if kwargs.get("json_body") is not None:
        base = json.loads(kwargs["json_body"])
    elif kwargs.get("body_file") is not None:
        raw = _read_body_file(kwargs["body_file"])
    if body.mode == "file":
        if body.media_type == "multipart/form-data":
            return _multipart(bc, kwargs, raw), body.media_type
        return raw, body.media_type
    if raw is not None:
        base = _load_structured(raw)
    if not isinstance(base, dict):
        if body.mode == "json":
            return json.dumps(base).encode(), body.media_type
        raise typer.BadParameter("--json must be a JSON object")
    if body.mode in ("flags", "mixed"):
        for o in body.flags:
            v = kwargs.get(_pyname(o.api_name))
            if v is not None:
                base[o.api_name] = _coerce(o, v)
    if body.mode in ("mixed", "json"):
        for n in body.complex_props:
            fpath = kwargs.get(_pyname(kebab(n)) + "_file")
            if fpath is not None:
                base[n] = _load_structured(_read_body_file(fpath))
        if body.mode == "flags" or base:
            return json.dumps(base).encode(), "application/json"
        return None, None
    return json.dumps(base).encode(), body.media_type


def _multipart(bc, kwargs, raw):
    body = bc.body
    boundary = uuid.uuid4().hex
    parts = []
    if body.file_prop:
        fname = kwargs.get("body_file") or "data"
        payload = raw if raw is not None else b""
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; '
            f'name="{body.file_prop}"; filename="{fname}"\r\n'
            f'Content-Type: application/octet-stream\r\n\r\n'
            .encode() + payload + b"\r\n")
    for o in body.flags:
        v = kwargs.get(_pyname(o.api_name))
        if v is not None:
            parts.append(
                f'--{boundary}\r\nContent-Disposition: form-data; '
                f'name="{o.api_name}"\r\n\r\n{_coerce(o, v)}\r\n'.encode())
    parts.append(f"--{boundary}--\r\n".encode())
    return (boundary.encode() + b"::" + b"".join(parts))


def _correlation_defaults(bc, headers):
    for o in bc.options:
        if o.kind == "header" and o.context and o.api_name not in headers:
            headers[o.api_name] = str(uuid.uuid4())


def _validate_params(bc, kwargs):
    for o in bc.options:
        v = kwargs.get(_pyname(o.api_name))
        if v is not None:
            _coerce(o, v)


def dispatch(bc, kwargs, ctx):
    _validate_params(bc, kwargs)
    path = bc.command.path
    for a in bc.arguments:
        path = path.replace("{" + a.api_name + "}",
                            str(kwargs[_pyname(a.cli_name)]))
    query = {}
    headers = {}
    for o in bc.options:
        v = kwargs.get(_pyname(o.api_name))
        if v is None:
            continue
        v = _coerce(o, v)
        if isinstance(v, bool):
            v = "true" if v else "false"
        if o.kind == "query":
            query[o.api_name] = v
        elif o.kind == "header":
            headers[o.api_name] = str(v)
    _correlation_defaults(bc, headers)
    body_bytes, media_type = _build_body(bc, kwargs)
    if media_type and media_type.startswith("multipart") and body_bytes:
        boundary, _, payload = body_bytes.partition(b"::")
        headers["Content-Type"] = \
            f"multipart/form-data; boundary={boundary.decode()}"
        body_bytes = payload
    elif media_type and body_bytes is not None:
        headers["Content-Type"] = media_type
    request = {"method": bc.command.method.upper(), "path": path,
               "query": query, "headers": headers, "body": body_bytes}
    response = ctx["transport"](request)
    status = response.get("status", 0)
    data = response.get("body", b"")
    if kwargs.get("output") and status < 400:
        with open(kwargs["output"], "wb") as f:
            f.write(data)
    elif data:
        text = data.decode("utf-8", "replace") if isinstance(data, bytes) \
            else str(data)
        try:
            text = json.dumps(json.loads(text), indent=2)
        except (json.JSONDecodeError, ValueError):
            pass
        typer.echo(text, err=status >= 400)
    if status >= 400:
        raise typer.Exit(status // 100)
    elif status == 0:
        typer.echo("transport error", err=True)
        raise typer.Exit(2)


def default_transport(base_url):
    import urllib.request
    import urllib.error

    def send(request):
        url = base_url.rstrip("/") + request["path"]
        if request["query"]:
            from urllib.parse import urlencode
            url += "?" + urlencode(request["query"])
        req = urllib.request.Request(
            url, data=request["body"], method=request["method"],
            headers=request["headers"])
        try:
            with urllib.request.urlopen(req) as r:
                return {"status": r.status, "headers": dict(r.headers),
                        "body": r.read()}
        except urllib.error.HTTPError as e:
            return {"status": e.code, "headers": dict(e.headers or {}),
                    "body": e.read()}
        except urllib.error.URLError:
            return {"status": 0, "headers": {}, "body": b""}
    return send


def build_app(bound, *, name, token, base_url="http://localhost",
              transport=None, out=None, err=None, compat=True):
    """Register every BoundCommand on a Typer app. `bound` is the list
    returned by bind.bind_all. With compat=True, preserved alias
    spellings from cli.compat are registered against the same
    handlers (parse-level aliases; dispatch is unchanged)."""
    app = typer.Typer(name=name, help=f"opal {token} (derived)",
                      no_args_is_help=True)
    ctx = {"transport": transport or default_transport(base_url),
           "out": out or sys.stdout, "err": err or sys.stderr}
    groups = {}

    def group(path):
        node = app
        for i, tok in enumerate(path):
            key = tuple(path[:i + 1])
            if key not in groups:
                g = typer.Typer(no_args_is_help=True)
                groups[key] = g
                node.add_typer(g, name=tok)
            node = groups[key]
        return node

    for bc in bound:
        parent = group([bc.command.group]) if bc.command.group else app
        parent.command(bc.command.command)(_make_handler(bc, ctx))
    if compat:
        try:
            from . import compat as _c
        except ImportError:
            from cli import compat as _c
        for alias, bc in _c.resolve_aliases(bound, token):
            toks = alias.split()
            if tuple(toks) in groups:
                # alias spelling collides with a canonical group:
                # the target becomes the group's default command
                groups[tuple(toks)].callback(
                    invoke_without_command=True)(
                    _make_handler(bc, ctx, group_default=True))
                continue
            parent = group(toks[:-1]) if len(toks) > 1 else app
            parent.command(toks[-1],
                           help=f"Alias for '{bc.command.tail}'.")(
                _make_handler(bc, ctx))
    return app


def build_root(specs, *, transport_map=None):
    """specs: {service_stem: resolved_spec}. Returns the `opal` app with
    one sub-app per service token."""
    from . import derive as _d, bind as _b
    root = typer.Typer(name="opal", no_args_is_help=True)
    for stem, spec in specs.items():
        dv = _d.derive(spec, stem=stem)
        bound = _b.bind_all(dv, spec)[0]
        token = dv.token
        app = build_app(bound, name=token, token=token,
                        transport=(transport_map or {}).get(token))
        root.add_typer(app, name=token)
    return root
