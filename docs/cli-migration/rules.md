# Step 2 — Universal CLI derivation rules (proposed)

Derives `opal <service> [parent] [group] <command>` for every operation,
deterministically, from standard OpenAPI only. No `x-opal-cli`, no
per-service tables, no vendor extensions.

Service token: `<compartment>` minus `opal-` (`opal look`, `opal think`,
`opal look-yolo`). Approved: health canonical is `service health`
(preserved exception — see flags); engine token is `look-yolo`.

## 1. Path → resource chain

1. Strip the `/api/v{N}/` prefix; record N (flag anything else).
2. Split remaining segments. `{name}` segments are item selectors
   (→ positional arguments, step 5); the rest are **name-segments**.
3. The last name-segment is an **action word** iff:
   - no other declared path continues it with a `{param}` child
     (if one does, it is a *nested resource* — e.g. `/intent/{id}/phrase`
     is a resource because `/intent/{id}/phrase/{phrase_id}` exists), and
   - it immediately follows a `{param}` (`.../{id}/cancel`) or sits in a
     run of ≥2 adjacent name-segments (`/config/save`, `/health/live`).
4. **Group** = all name-segments except a trailing action word, joined
   with `-`. No `parent` is ever derived.
   - `/engine/{id}/capabilities` → group `engine`, action `capabilities`
   - `/intent/{id}/phrase` → group `intent-phrase`
   - `/slot/{id}/value/{vid}/alias` → group `slot-value-alias`
   - `/generate/stream/incremental` → group `generate-stream`, action
     `incremental` (only >2 namespace run in the corpus — flagged)
   - `/health/` → group `health` (single name; `live`/`ready` are
     actions on it)

## 2. Command (semantic action) — operationId primary

1. Split `operationId` on `_`. Drop tokens that are: `opal`; a word of the
   spec file stem (`opal_look_yolo` → `opal`,`look`,`yolo`); or a *group*
   name-segment or its naive `+s`/`+es` plural.
   - `opal_engine_patch` → `[patch]`; `yolo_engines_list` → `[list]`;
     `list_phrases` on `intent-phrase` → `[list]` (`phrases` = `phrase`+s).
2. Drop leading/trailing tokens that normalize to a **generic verb**
   (`{list, show, add, set, update, remove}` after step-3 mapping):
   - `show_recognition_status` → `[status]`; `opal_health_live_get` →
     `[live]`; `get_stream_snapshot` → `[snapshot]`.
3. Normalize the surviving first token through the **verb map**
   (`create→add, get→show, patch→update, put→set, delete→remove`;
   all other tokens pass through), then kebab-join all survivors:
   - `watch_stream_video` (minus `stream`) → `[watch, video]` → `watch-video`
   - `predict_image` (minus `predict`) → `image`
   - `clear_events` (minus `events`) → `clear`
4. Fallbacks, in order, when the remainder is empty:
   a. the path action word (normalized kebab: `test_text` → `test-text`);
   b. single-segment paths: **collapse** — the segment itself is the
      command, top-level, no group (`yolo_predict` → `opal look-yolo predict`);
   c. HTTP method on collection/item: GET coll→`list`, GET item→`show`,
      POST→`add`, PUT→`set`, PATCH→`update`, DELETE→`remove`.

## 3. Verb map and generic set

| opid token | command | | opid token | command |
|---|---|---|---|---|
| create | add | | put | set |
| get | show | | delete | remove |
| patch | update | | list/show/add/set/update/remove | identity |

Generic set (dropped at remainder ends): `list show add set update remove`.
These five maps are universal — identical for every service and kernel op.

## 4. Collisions and flags

- Two ops deriving the same `[parent] [group] command` in one service →
  reported collision; never silently resolved.
- Every derived op records which rules fired (remainder-empty fallback,
  generic-trim, stem-strip, deep-namespace, collapse) and divergences
  from the baseline `x-opal-cli` canonical and doc-observed spellings.
- Aliases are not derivable — they are convenience metadata evaluated
  for preservation at step 7/8, not generated here.

## 5. Deliberate non-goals

- No `parent` derivation (`config setting`, `data event`, `service
  health` are preservation decisions, not derivable structure).
- No singularization of path names (paths are already singular; the
  yolo `engines`/`models` *bindings* are flagged as inconsistent).
- HTTP method never names the command; it only breaks the last-resort
  tie (4c) and validates nothing else.

## 6. Arguments and options (step 5)

`cli/bind.py` binds each derived command to its REST surface:

- **Path params** -> required positional arguments, kebab-case, in path
  order.
- **Query/header params** -> `--kebab-case` options; `required` follows
  the contract. `X-Opal-*` correlation headers become *context* options
  (`context=True` — transport-managed, still listed for completeness).
- **JSON request bodies** -> properties classified by schema:
  - scalar (`string|integer|number|boolean`, nullable `anyOf` variants
    included) -> flag `--kebab-case`.
  - `any` (unconstrained or composition spanning complex types) -> flag
    parsed as JSON-or-string (`--value '{...}'`).
  - complex (`object`, `array`) -> NOT a flag; body input only.
  - All props flag-able -> mode `flags` (required props become required
    flags when the body is required).
  - Any complex prop -> mode `mixed`: scalar flags remain as
    conveniences (all optional); the whole body is always submittable
    via `--json` / file / stdin.
  - No flag-able props -> mode `json` (body input only).
- **Non-JSON bodies** -> mode `file`: raw passthrough via `--file`/stdin;
  `multipart/form-data` exposes the binary prop as `--file` and scalar
  form fields as flags.
- **Validation metadata** -> `enum`, `minimum`/`maximum`, `pattern`,
  `default` are carried on each option; `boolean` options get
  `--flag/--no-flag` duals (`dual=True`).
- **Name collisions** -> detected and deterministically disambiguated
  by source prefix (`--query-x`, `--body-x`, `--header-x`); reported,
  never silently dropped. Corpus: zero collisions.
- Positional-vs-flag style is the universal rule (path params are
  positionals). Baseline conventions that bound path params as options
  (e.g. `--name` -> `path:key`) are a documented divergence for
  step 7/8 compat aliasing.
