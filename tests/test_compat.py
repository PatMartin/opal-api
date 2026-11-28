"""Canonical-only CLI surface (post-alias-removal).

Every compat alias layer was dropped: no preserved group spellings
(`setting`, `settings`, `config setting`), no plural group aliases
(`engines`, `models`, `config-settings`), no service spellings
(say `generate`/`stream`/`stream-incremental`, think `ask`/`chat`,
`task create`), and no flag aliases (`--in`, `--out`). The retired
`service health`/`info health` spellings resolve to nothing as well.

Canonical commands still dispatch normally, and bind-level input
conveniences that are not aliases (`--{prop}-file` complex-prop file
inputs, `-o` short output flag) keep working.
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

    # -- no alias layer is registered anywhere ----------------------------
    for path in spec_util.module_specs():
        stem = os.path.splitext(os.path.basename(path))[0]
        spec = spec_util.load(path)
        dv = D.derive(spec, stem=stem)
        bound = B.bind_all(dv, spec)[0]
        check(compat.resolve_aliases(bound, dv.token) == [],
              f"{stem}: zero compat aliases resolve")

    # -- every retired/alias spelling is rejected, no request dispatched --
    cases = {
        "opal_look": [
            ["service", "health"], ["info", "health"], ["health", "show"],
            ["setting", "list"], ["settings", "list"],
            ["config", "setting", "list"], ["config-settings", "list"],
            ["profiles", "list"], ["engines", "list"],
        ],
        "opal_look_yolo": [
            ["engines", "list"], ["models", "load", "m1"],
        ],
        "opal_say": [
            ["generate", "--text", "hi"], ["stream", "--text", "hi"],
            ["stream-incremental", "--file", "-"],
        ],
        "opal_think": [
            ["task", "create"], ["ask"], ["chat"],
        ],
    }
    for stem, spellings in cases.items():
        reqs = []
        app = app_for(stem, reqs)
        for spelling in spellings:
            reqs.clear()
            r = runner.invoke(app, spelling)
            check(r.exit_code != 0 and not reqs,
                  f"{stem}: {' '.join(spelling)} -> not a command",
                  str(r.exit_code))

    # -- flag aliases rejected ---------------------------------------------
    reqs = []
    app = app_for("opal_look", reqs)
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     delete=False) as f:
        json.dump({"snapshot": {"s": 1}}, f)
        fname = f.name
    r = runner.invoke(app, ["config", "load", "--if-match", "x",
                            "--in", fname])
    check(r.exit_code != 0 and not reqs, "--in rejected", str(r.exit_code))
    os.unlink(fname)
    with tempfile.NamedTemporaryFile("rb", delete=False) as f:
        outf = f.name
    r = runner.invoke(app, ["config-setting", "list", "--out", outf])
    check(r.exit_code != 0 and not reqs, "--out rejected", str(r.exit_code))
    os.unlink(outf)

    # -- canonical commands still dispatch ----------------------------------
    reqs = []
    app = app_for("opal_look", reqs)
    for spelling in (["config-setting", "list"], ["engine", "list"],
                     ["profile", "list"]):
        reqs.clear()
        r = runner.invoke(app, spelling)
        check(r.exit_code == 0 and reqs,
              f"opal_look: {' '.join(spelling)}", str(r.exit_code))

    sreqs = []
    sapp = app_for("opal_say", sreqs)
    r = runner.invoke(sapp, ["generate", "speech", "--text", "hi"])
    check(r.exit_code == 0
          and sreqs[0]["path"] == "/api/v1/generate"
          and sreqs[0]["method"] == "POST",
          "say generate speech canonical", r.output[:200])

    treqs = []
    tapp = app_for("opal_think", treqs)
    r = runner.invoke(tapp, ["task", "add", "--file", "-"],
                      input='{"title": "t1"}\n')
    check(r.exit_code == 0 and treqs[0]["method"] == "POST"
          and treqs[0]["path"] == "/api/v1/task/",
          "think task add canonical", str(r.exit_code))

    # -- non-alias conveniences still work ----------------------------------
    # canonical --file body input
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     delete=False) as f:
        json.dump({"snapshot": {"s": 1}}, f)
        fname = f.name
    reqs.clear()
    r = runner.invoke(app, ["config", "load", "--if-match", "x",
                            "--file", fname])
    check(r.exit_code == 0
          and json.loads(reqs[0]["body"]) == {"snapshot": {"s": 1}},
          "--file body input", r.output[:200])
    os.unlink(fname)

    # -o short output flag (POSIX convention, not a compat alias)
    with tempfile.NamedTemporaryFile("rb", delete=False) as f:
        outf = f.name
    reqs.clear()
    r = runner.invoke(app, ["config-setting", "list", "-o", outf])
    check(r.exit_code == 0
          and open(outf, "rb").read() == b'{"ok": true}',
          "-o output flag", str(r.exit_code))
    os.unlink(outf)

    # per-prop complex body file input: --shared-file on profile add
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     delete=False) as f:
        json.dump({"persona": "p"}, f)
        sf = f.name
    reqs.clear()
    r = runner.invoke(app, ["profile", "add", "--name", "n",
                            "--if-match", "x", "--shared-file", sf])
    check(r.exit_code == 0
          and json.loads(reqs[0]["body"])["shared"] == {"persona": "p"},
          "--shared-file merges complex prop", r.output[:200])
    os.unlink(sf)

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
