# CLI derivation — final audit (migration step 10)

## Scorecard

| metric | before (baseline) | after (derived) |
|---|---|---|
| operations | 263 module + 28 kernel | same (no REST change) |
| command source | `x-opal-cli` descriptors + docs | pure derivation from OpenAPI 3.1 |
| bound ops (descriptors) | 181 | 0 descriptors; 263 derived |
| canonical match vs baseline | — | 95 exact, 48 intentional-simplification, 30 preserved via compat, 8 cosmetic (plural), 82 previously unbound |
| collisions | n/a | 0 |
| underived | n/a | 0 |
| `x-opal-cli*` keys in specs | 70 | 0 |

Derived pipeline: `cli/openapi.py` (resolver) -> `cli/derive.py`
(command tree) -> `cli/bind.py` (args/options/body) ->
`cli/runtime.py` (Typer registration + REST dispatch) ->
`cli/compat.py` (compat layer; alias tables currently empty — all preserved spellings removed).

## How a new operation becomes a CLI command

Add a well-formed OpenAPI operation — that is all:

1. Declare the path under `/api/v1/...` with an `operationId` following
   the `<service>_<resource>_<verb>` convention.
2. `derive()` picks the resource group from the path segments and the
   command from the `operationId` remainder (verbs normalized).
3. `bind()` turns path params into positionals, query/header params
   into options, scalar body props into flags, and complex bodies into
   `--json`/`--file` input — with enums, ranges and requiredness.
4. `runtime.build_app()` registers it on the service's Typer app;
   `dispatch()` serializes and sends it.

No mapping code, annotations, or registration edits. Proven in
`tests/test_audit.py` §6 by synthesizing a new `widget rename`
operation end-to-end.

## CI enforcement

`tests/test_audit.py` fails if any operation is underived, collides,
is unbound, or if `x-opal-cli*` reappears. Wired into
`npm run check` (`test:derive`, `test:resolver`, `test:runtime`,
`test:compat`, `test:audit`) and the `openapi-validate` workflow
("Run derived CLI coverage checks" stage).

## Preserved spellings (compat aliases)

None. All compat aliases were removed: group aliases
(`setting`/`settings`/`config setting`), plural groups (`engines`,
`models`, `config-settings`), service tail aliases (`say generate`,
`say stream`, `say stream-incremental`, `think ask`, `think chat`),
command aliases (`think task create`), and `--in`/`--out` flag
aliases. The `cli/compat.py` machinery remains as a no-op layer.

## Known limitations

- Health probes derive machine commands (`health live`/`health
  ready`) — previously unbound by policy; now uniformly derived.
- `--name NAME` (baseline path-param option) became positional `KEY`
  (approved positional convention).
- `--shared`/`--module` per-prop file inputs became universal
  `--shared-file`/`--modules-file`.
- Doc-only composite surfaces with no REST ops (`regression`) have no
  commands.
- Bundled docs normalize some body schemas to plain objects; `_deref`
  resolves component refs so bindings stay equivalent.
- `baseline.json`-dependent checks skip when the migration baseline
  file is absent (fresh clones); derivation coverage checks do not.
