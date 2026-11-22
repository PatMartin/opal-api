"""Compat aliases end-to-end (migration step 8).

Preserved spellings route to the same derived command + bindings:
`service health`, `config setting ...`, `info health`, yolo plural
groups (`engines`/`models`), say doc spellings (`generate`, `stream`,
`stream-incremental`), baseline alias `task create`, input aliases
`--in`/`--out`, and per-prop `--{prop}-file` body inputs.
"""
import json
import os
import sys
import tempfile

from typer.testing import CliRunner

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import spec_util  # noqa: E402
from cli import derive as D, bind as B, runtime, compat  # noqa: E402

failures = 0
runner = CliRunner()


def check(ok, name, detail=""):
    global failures
    print(("PASS" if ok else "FAIL"), name, detail if detail else "")
    failures += 0 if ok else 1


def app_for(stem, requests):
    spec_path = [p for p in spec_util.module_specs()
                 if p.endswith(stem + ".yaml")][0]
    spec = spec_util.load(spec_path)
    dv = D.derive(spec, stem=stem)
    bound = B.bind_all(dv, spec)[0]

    def transport(req):
        requests.append(req)
        return {"status": 200, "headers": {}, "body": b'{"ok": true}'}
    return runtime.build_app(bound, name=dv.token, token=dv.token,
                             transport=transport)


def main():
    sys.stdout.reconfigure(errors="replace")

    # service health (approved canonical spelling) + stale alias
    reqs = []
    app = app_for("opal_look", reqs)
    for spelling in (["service", "health"], ["info", "health"],
                     ["health", "show"]):
        reqs.clear()
        r = runner.invoke(app, spelling)
        check(r.exit_code == 0 and reqs
              and reqs[0]["method"] == "GET"
              and reqs[0]["path"] == "/api/v1/health/",
              f"{' '.join(spelling)} -> health op",
              str(r.exit_code))

    # config setting parent preserved on every service
    for stem in ("opal_look", "opal_event", "opal_think"):
        reqs = []
        app = app_for(stem, reqs)
        r = runner.invoke(app, ["config", "setting", "list"])
        check(r.exit_code == 0
              and reqs[0]["path"] == "/api/v1/setting/",
              f"{stem}: config setting list", str(r.exit_code))
        reqs.clear()
        r = runner.invoke(app, ["config", "setting", "set", "k",
                                "--value", "1", "--if-match", "x"])
        check(r.exit_code == 0
              and reqs[0]["method"] == "PUT"
              and json.loads(reqs[0]["body"]) == {"value": 1},
              f"{stem}: config setting set", r.output[:200])

    # yolo plural group aliases
    reqs = []
    yapp = app_for("opal_look_yolo", reqs)
    r = runner.invoke(yapp, ["engines", "list"])
    check(r.exit_code == 0 and reqs[0]["path"] == "/api/v1/engine/",
          "yolo engines list", str(r.exit_code))
    reqs.clear()
    r = runner.invoke(yapp, ["models", "load", "m1"])
    check(r.exit_code == 0 and "model/m1/load" in reqs[0]["path"],
          "yolo models load", str(r.exit_code))

    # say documented spellings
    reqs = []
    sapp = app_for("opal_say", reqs)
    r = runner.invoke(sapp, ["generate", "--text", "hi"])
    check(r.exit_code == 0
          and reqs[0]["path"] == "/api/v1/generate"
          and reqs[0]["method"] == "POST",
          "say generate (doc spelling)", r.output[:200])
    reqs.clear()
    r = runner.invoke(sapp, ["stream", "--text", "hi"])
    check(r.exit_code == 0
          and reqs[0]["path"] == "/api/v1/generate/stream",
          "say stream (doc spelling)", r.output[:200])
    reqs.clear()
    r = runner.invoke(sapp, ["stream-incremental", "--file", "-"],
                      input='{"text": "hi"}\n')
    check(r.exit_code == 0
          and reqs[0]["path"]
          == "/api/v1/generate/stream/incremental",
          "say stream-incremental (ndjson stdin)", r.output[:200])

    # think baseline alias `task create`
    reqs = []
    tapp = app_for("opal_think", reqs)
    r = runner.invoke(tapp, ["task", "create", "--file", "-"],
                      input='{"title": "t1"}\n')
    check(r.exit_code == 0 and reqs[0]["method"] == "POST"
          and reqs[0]["path"] == "/api/v1/task/",
          "think task create alias", str(r.exit_code))

    # --in file-input alias and --out output alias
    reqs = []
    app = app_for("opal_look", reqs)
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     delete=False) as f:
        json.dump({"snapshot": {"s": 1}}, f)
        fname = f.name
    r = runner.invoke(app, ["config", "load", "--if-match", "x",
                            "--in", fname])
    check(r.exit_code == 0
          and json.loads(reqs[0]["body"]) == {"snapshot": {"s": 1}},
          "--in aliases --file", r.output[:200])
    os.unlink(fname)
    with tempfile.NamedTemporaryFile("rb", delete=False) as f:
        outf = f.name
    r = runner.invoke(app, ["setting", "list", "--out", outf])
    check(r.exit_code == 0
          and open(outf, "rb").read() == b'{"ok": true}',
          "--out aliases --output")
    os.unlink(outf)

    # per-prop complex body file input: --shared-file on profile add
    reqs.clear()
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     delete=False) as f:
        json.dump({"persona": "p"}, f)
        sf = f.name
    r = runner.invoke(app, ["profile", "add", "--name", "n",
                            "--if-match", "x", "--shared-file", sf])
    check(r.exit_code == 0
          and json.loads(reqs[0]["body"])["shared"] == {"persona": "p"},
          "--shared-file merges complex prop", r.output[:200])
    os.unlink(sf)

    # canonical still primary; no alias shadows a canonical tail
    spec = spec_util.load(
        os.path.join(ROOT, "openapi", "opal_look.yaml"))
    dv = D.derive(spec, stem="opal_look")
    bound = B.bind_all(dv, spec)[0]
    aliases = compat.resolve_aliases(bound, "look")
    check(all(a not in {b.command.tail for b in bound}
              for a, _ in aliases),
          "aliases never shadow canonical tails")

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
