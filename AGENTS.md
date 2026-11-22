# AGENTS.md — OPAL API

## OpenAPI and CLI design
- OpenAPI 3.1 is the authoritative REST contract and source for CLI derivation.
- Derive CLI command hierarchy from resource paths and semantic actions from `operationId`.
- Derive positional arguments, flags, types, validation, and help from standard parameters, request bodies, schemas, summaries and descriptions.
- Resolve internal and external `$ref` references, including shared kernel Path Items.
- Do not introduce `x-opal-cli`, `x-opal-cli-format`, equivalent CLI vendor extensions, manually maintained operation mappings, or service-specific mapping tables.
- Every supported REST operation must yield exactly one unique canonical CLI command. Detect ambiguity, collisions and unsupported schemas; never silently guess or omit operations.
- Support structured JSON or file/stdin input for bodies too complex to flatten into flags.
- Keep CLI-only conveniences in reusable CLI code, not OpenAPI.
- Prefer small universal conventions and standard OpenAPI improvements over additional abstractions.

## Compatibility and change control
- Preserve existing CLI names unless clearly inconsistent with the approved universal conventions.
- Treat aliases as compatibility obligations to evaluate, not a reason to recreate mapping metadata.
- Do not change REST paths, methods, schemas, behavior, or `operationId` solely for CLI aesthetics.
- Treat `operationId` changes as potentially breaking generated clients.
- Report and obtain approval before breaking compatibility.
- Test reference resolution, command coverage, naming, bindings, serialization and validation.
- Report actual tests run, passed, failed and skipped. Never claim unexecuted tests.

## Temporary migration exception
- Existing `x-opal-cli` metadata may remain as a read-only compatibility baseline through migration steps 1–8.
- Do not add new legacy mappings. Remove existing metadata only after fidelity tests pass and removal is approved.
- Remove this exception after migration step 9.
