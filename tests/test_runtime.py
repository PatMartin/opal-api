"""Generic Typer execution + REST dispatch (migration step 6).

Integration tests invoke derived commands through typer's CliRunner
against a mock transport; assertions cover positional/flag binding,
body serialization by mode, correlation headers, file/stdin input,
output files and error exit codes. No per-operation dispatch code.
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
from cli import derive as D, bind as B, runtime  # noqa: E402

failures = 0
runner = CliRunner()


def check(ok, name, detail=""):
    global failures
    print(("PASS" if ok else "FAIL"), name, detail if detail else "")
    failures += 0 if ok else 1


def app_for(stem, requests, status=200, body=b'{"ok": true}'):
    spec = spec_util.load(
        os.path.join(ROOT, "openapi", stem + ".yaml"))
    dv = D.derive(spec, stem=stem)
    bound = B.bind_all(dv, spec)[0]

    def transport(req):
        requests.append(req)
        return {"status": status, "headers": {}, "body": body}
    return runtime.build_app(bound, name=dv.token, token=dv.token,
                             transport=transport)


def main():
    sys.stdout.reconfigure(errors="replace")
    reqs = []
    app = app_for("opal_look", reqs)
    r = runner.invoke(app, ["model", "load", "yolo"])
    check(r.exit_code == 0, "model load exit 0", str(r.exit_code))
    check(reqs[0]["method"] == "POST"
          and reqs[0]["path"] == "/api/v1/model/yolo/load",
          "model load binds positional into path", str(reqs[0]))
    check('"ok": true' in r.output, "response JSON printed")

    reqs.clear()
    r = runner.invoke(app, ["setting", "set", "ui.theme",
                            "--value", "dark", "--if-match", "v1"])
    check(r.exit_code == 0, "setting set exit 0", r.output[:300])
    if r.exit_code == 0:
        check(reqs[0]["method"] == "PUT"
              and reqs[0]["path"] == "/api/v1/setting/ui.theme",
              "setting key positional in path")
        check(json.loads(reqs[0]["body"]) == {"value": "dark"},
              "--value serialized into JSON body",
              str(reqs[0]["body"]))
        check(reqs[0]["headers"].get("If-Match") == "v1",
              "If-Match header bound")
        ctx_hdrs = [h for h in reqs[0]["headers"]
                    if h.startswith("X-Opal-")]
        check(len(ctx_hdrs) == 4, "correlation headers auto-set",
              str(ctx_hdrs))

    reqs.clear()
    r = runner.invoke(app, ["setting", "list"])
    check(r.exit_code == 0 and reqs[0]["method"] == "GET",
          "setting list GET", str(r.exit_code))

    # query option binding + numeric coercion
    ev_reqs = []
    eapp = app_for("opal_event", ev_reqs)
    r = runner.invoke(eapp, ["event", "list", "--limit", "5"])
    check(r.exit_code == 0 and ev_reqs[0]["query"].get("limit") == 5,
          "limit query option bound as int", str(ev_reqs[0]["query"]))
    r = runner.invoke(eapp, ["event", "list", "--limit", "0"])
    check(r.exit_code != 0, "limit below minimum rejected",
          str(r.exit_code))

    # mixed body: JSON base + flag overlay
    reqs.clear()
    r = runner.invoke(app, ["profile", "add", "--name", "n1", "--if-match", "x",
                            "--json", '{"shared": {"a": 1}}'])
    check(r.exit_code == 0, "profile add mixed exit", r.output[:300])
    if r.exit_code == 0:
        check(json.loads(reqs[0]["body"]) == {"shared": {"a": 1},
                                              "name": "n1"},
              "json base + flag overlay", str(reqs[0]["body"]))

    # json-only body
    reqs.clear()
    r = runner.invoke(app, ["config", "load", "--if-match", "x",
                            "--json", '{"snapshot": {"x": 2}}'])
    check(r.exit_code == 0
          and json.loads(reqs[0]["body"]) == {"snapshot": {"x": 2}},
          "config load --json body", r.output[:300])

    # body via --file and stdin
    reqs.clear()
    with tempfile.NamedTemporaryFile("w", suffix=".json",
                                     delete=False) as f:
        json.dump({"snapshot": {"y": 3}}, f)
        fname = f.name
    r = runner.invoke(app, ["config", "load", "--if-match", "x", "--file", fname])
    check(r.exit_code == 0
          and json.loads(reqs[0]["body"]) == {"snapshot": {"y": 3}},
          "config load --file body", r.output[:300])
    os.unlink(fname)
    reqs.clear()
    r = runner.invoke(app, ["config", "load", "--if-match", "x", "--file", "-"],
                      input='{"snapshot": {"z": 4}}')
    check(r.exit_code == 0
          and json.loads(reqs[0]["body"]) == {"snapshot": {"z": 4}},
          "config load stdin body", r.output[:300])

    # multipart file upload
    lis_reqs = []
    lapp = app_for("opal_listen", lis_reqs)
    with tempfile.NamedTemporaryFile("wb", suffix=".wav",
                                     delete=False) as f:
        f.write(b"RIFFfake")
        wav = f.name
    r = runner.invoke(lapp, ["recognition", "test-audio",
                             "--file", wav])
    check(r.exit_code == 0, "test-audio multipart exit", r.output[:400])
    if r.exit_code == 0:
        ct = lis_reqs[0]["headers"].get("Content-Type", "")
        check(ct.startswith("multipart/form-data; boundary="),
              "multipart content type", ct)
        check(b"RIFFfake" in lis_reqs[0]["body"], "file bytes in body")
    os.unlink(wav)

    # boolean dual flags
    reqs.clear()
    r = runner.invoke(app, ["persona", "add", "--persona-id", "p1",
                            "--name", "p1", "--if-match", "x",
                            "--no-enabled"])
    check(r.exit_code == 0
          and json.loads(reqs[0]["body"]).get("enabled") is False,
          "--no-enabled serializes false", r.output[:300])

    # error mapping: HTTP status class -> exit code, body on stderr
    bad_reqs = []
    bapp = app_for("opal_look", bad_reqs, status=404,
                   body=b'{"error": "nope"}')
    r = runner.invoke(bapp, ["model", "show", "ghost"])
    check(r.exit_code == 4, "404 -> exit 4", str(r.exit_code))
    bapp5 = app_for("opal_look", [], status=503, body=b"down")
    r = runner.invoke(bapp5, ["model", "list"])
    check(r.exit_code == 5, "503 -> exit 5", str(r.exit_code))

    # --output writes the response body
    with tempfile.NamedTemporaryFile("rb", delete=False) as f:
        outf = f.name
    reqs.clear()
    r = runner.invoke(app, ["model", "list", "--output", outf])
    check(r.exit_code == 0 and open(outf, "rb").read() == b'{"ok": true}',
          "--output writes body", r.output[:200])
    os.unlink(outf)

    # help lists derived commands (zero per-op wiring)
    r = runner.invoke(app, ["--help"])
    check("model" in r.output and "persona" in r.output,
          "--help lists derived groups")
    r = runner.invoke(app, ["model", "--help"])
    check("load" in r.output and "unload" in r.output,
          "group help lists commands")

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
