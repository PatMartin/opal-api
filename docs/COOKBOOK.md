# The OPAL CLI Cookbook

*Recipes for five services that can hear you, see your porch, think about it, gossip over an event bus, and announce the verdict out loud.*

This cookbook describes the unified `opal` [Typer](https://typer.tiangolo.com/) CLI implied by the v2.0.0 OpenAPI contracts in [`openapi/`](../openapi) and the shared kernel at [`openapi/shared/opal_kernel.yaml`](../openapi/shared/opal_kernel.yaml). Every command maps to exactly one REST operation in those contracts.

One honest caveat before the fun starts: this repository ships contracts, not an `opal` executable. Treat this as the menu for a restaurant whose kitchen is specified in great detail.

## Contents

- [Before you cook](#before-you-cook)
- [Part 1: Interface](#part-1-interface)
  - [opal-say](#opal-say) · [opal-listen](#opal-listen) · [opal-look](#opal-look) · [opal-think](#opal-think) · [opal-bus](#opal-bus)
- [Part 2: Usecases](#part-2-usecases)
  - [opal-say](#opal-say-usecases) · [opal-listen](#opal-listen-usecases) · [opal-look](#opal-look-usecases) · [opal-think](#opal-think-usecases) · [opal-bus](#opal-bus-usecases)
- [Part 3: Combined](#part-3-combined)
  - [Plumbing](#plumbing-do-this-once)
  - [Voice lab](#voice-lab) · [Eyes on the property](#eyes-on-the-property) · [The classroom](#the-classroom) · [Voice assistant](#voice-assistant) · [Home automation](#home-automation) · [Office and computer](#office-and-computer) · [Fleet operations](#fleet-operations)

## Before you cook

### How commands are named

Command names are derived deterministically from the OpenAPI contract — the resource hierarchy in the path supplies the group and the `operationId` supplies the verb (`list`, `add`, `show`, `update`, `remove`, plus explicit verbs for operational endpoints). The grammar is:

```text
opal <service> [parent] [group] <command>
```

The CLI exposes the derived canonical vocabulary only — no compat aliases. Command names in this cookbook follow the derived vocabulary.

### How options are named

- Path parameters become positional arguments: `/voice/{voice_id}` becomes `<voice_id>`.
- Query parameters and JSON body fields become kebab-case options: `engine_voice_ref` becomes `--engine-voice-ref`.
- Booleans become flag pairs: `--enabled/--no-enabled`.
- Objects and arrays are passed as JSON: `--stages '[...]'`.
- Structured profile input is file-based: `--file FILE` submits a whole portable document, `--shared FILE` the shared section, and `--module FILE` the service's own `modules.<id>` compartment (YAML or JSON, chosen by file extension).
- A request's primary payload is a flag: `--prompt` on `task add`, `--text` on `say generate speech` and `say generate stream-speech`.
- Request headers become options: `--if-match`, `--idempotency-key`, `--last-event-id`, `--range`.

### Client-side conveniences

These live in the CLI, not in the contracts. The recipes lean on them, so here they are in plain sight:

| Convenience | Behavior |
|---|---|
| `--if-match` is optional | Configuration mutations require a strong `If-Match` ETag. When you omit the option, the CLI reads the current ETag first and sends it for you. |
| `--output PATH` | Write a binary or JSON response body to a file. |
| `-` as a value | Read the value from standard input, for example `opal say generate speech --text -`. |
| `@path` as a value | Read the value from a file, for example `opal say generate speech --text @chapter-one.txt`. |
| Output | Commands print JSON on standard output unless the response is binary. |

### Assumptions in the examples

- **Addresses.** Bus, Say, and Think all list `127.0.0.1:8080` as their example server; Look lists `127.0.0.1:8082` and Listen lists `localhost:8000`. Since three services cannot share one port, where a recipe needs one service to call another it assumes Bus on `8080`, Say on `8081`, Look on `8082`, Think on `8083`, and Listen on `8000`. Adjust to your deployment.
- **Identifiers.** Voices (`en-gb-alan-low`), engines (`piper`), cameras (`cam-front`), models (`ollama:llama3.2`), and IDs such as `ses-42` or `tsk-123` are examples. Use the IDs your services return.
- **Shell.** Examples use POSIX quoting. In PowerShell, keep the single quotes around JSON and escape inner double quotes as your version requires.
- **Copy button.** Every snippet is a fenced code block, so GitHub and most Markdown viewers render a copy button in its top-right corner.

---

## Part 1: Interface

### opal-say

Text-to-speech over engines already installed on the host, such as Piper or Kokoro. Say registers and uses voices; it never downloads models and never plays audio itself.

#### Typer command tree

```text
opal say
├── generate              speech | stream-speech
├── generate-stream       speech-incremental
├── voice                 list | add | show | update | remove | validate | test
├── profile               list | add | show | update | remove | activate
├── config
│   ├── save                [--output FILE]
│   ├── load                [--file FILE]
│   └── validate            [--file FILE]
├── config-setting          list | show | set | remove
└── service               start | stop | log
```

#### REST tree

```text
/api/v1
├── /voice/                                 GET, POST
│   └── /{voice_id}                         GET, PATCH, DELETE
│       ├── /validate                       POST
│       └── /test                           POST
├── /profile/                               GET, POST
│   └── /{profile_id}                       GET, PATCH, DELETE
│       └── /activate                       POST
├── /generate                               POST
│   └── /stream                             POST
│       └── /incremental                    POST
├── /config
│   ├── /save                               POST
│   ├── /load                               POST
│   ├── /validate                           POST
│   └── /setting/                           GET
│       └── /{key}                          GET, PUT, DELETE
└── /service
    ├── /start                              POST
    ├── /stop                               POST
    └── /log                                GET
```

#### Commands

| COMMAND | OPTIONS | DESCRIPTION |
|---|---|---|
| `opal say voice list` | `--engine-id ID`, `--language TEXT`, `--enabled/--no-enabled` | List Voice. `GET /api/v1/voice/` |
| `opal say voice add` | `--if-match ETAG`, `--voice-id ID`, `--name TEXT`, `--description TEXT`, `--engine-id ID`, `--engine-voice-ref TEXT`, `--language TEXT`, `--enabled/--no-enabled`, `--engine-options JSON` | Register Voice. `POST /api/v1/voice/` |
| `opal say voice show` | `<voice_id>` | Get Voice. `GET /api/v1/voice/{voice_id}` |
| `opal say voice update` | `<voice_id>`, `--if-match ETAG`, `--name TEXT`, `--description TEXT`, `--engine-id ID`, `--engine-voice-ref TEXT`, `--language TEXT`, `--enabled/--no-enabled`, `--engine-options JSON` | Update Voice. `PATCH /api/v1/voice/{voice_id}` |
| `opal say voice remove` | `<voice_id>`, `--if-match ETAG` | Unregister Voice. `DELETE /api/v1/voice/{voice_id}` |
| `opal say voice validate` | `<voice_id>` | Validate Voice. `POST /api/v1/voice/{voice_id}/validate` |
| `opal say voice test` | `<voice_id>`, `--text TEXT`, `--speed FLOAT`, `--volume FLOAT`, `--output-format [wav\|pcm]`, `--sample-rate INT`, `--engine-options JSON`, `--output PATH` | Test Voice. `POST /api/v1/voice/{voice_id}/test` |
| `opal say profile list` | — | List profiles. `GET /api/v1/profile/` |
| `opal say profile add` | `--if-match ETAG`, `--file FILE`, `--name TEXT`, `--description TEXT`, `--is-active/--no-is-active`, `--shared FILE`, `--module FILE` | Create profile. `POST /api/v1/profile/` |
| `opal say profile show` | `<profile_id>` | Get profile. `GET /api/v1/profile/{profile_id}` |
| `opal say profile update` | `<profile_id>`, `--if-match ETAG`, `--file FILE`, `--name TEXT`, `--description TEXT`, `--is-active/--no-is-active`, `--shared FILE`, `--module FILE` | Update profile. `PATCH /api/v1/profile/{profile_id}` |
| `opal say profile remove` | `<profile_id>`, `--if-match ETAG` | Delete profile. `DELETE /api/v1/profile/{profile_id}` |
| `opal say profile activate` | `<profile_id>`, `--if-match ETAG` | Activate profile. `POST /api/v1/profile/{profile_id}/activate` |
| `opal say generate speech` | `--text TEXT`, `--profile-id ID`, `--voice-id ID`, `--persona TEXT`, `--engine-id ID`, `--speed FLOAT`, `--volume FLOAT`, `--sample-rate INT`, `--engine-options JSON`, `--output-format [wav\|pcm]`, `--output PATH` | Synthesize completed WAV or raw PCM audio from text. `POST /api/v1/generate` |
| `opal say generate stream-speech` | `--text TEXT`, `--profile-id ID`, `--voice-id ID`, `--persona TEXT`, `--engine-id ID`, `--speed FLOAT`, `--volume FLOAT`, `--sample-rate INT`, `--engine-options JSON`, `--output PATH` | Synthesize progressive raw `s16le` mono PCM from text. `POST /api/v1/generate/stream` |
| `opal say config save` | `--output FILE` | Save snapshot to managed store or file. `POST /api/v1/config/save` |
| `opal say config load` | `--file FILE` | Load managed or file snapshot atomically. `POST /api/v1/config/load` |
| `opal say config validate` | `--file FILE` | Validate live config or a file snapshot. `POST /api/v1/config/validate` |
| `opal say config-setting list` | — | List settings. `GET /api/v1/config/setting/` |
| `opal say config-setting show` | `<key>` | Get setting. `GET /api/v1/config/setting/{key}` |
| `opal say config-setting set` | `<key>`, `--value VALUE` | Set setting override. `PUT /api/v1/config/setting/{key}` |
| `opal say config-setting remove` | `<key>` | Remove setting override. `DELETE /api/v1/config/setting/{key}` |
| `opal say service start` | `--append/--no-append` | Start service. `POST /api/v1/service/start` |
| `opal say service stop` | — | Stop service. `POST /api/v1/service/stop` |
| `opal say service log` | `--lines INT` | Tail service log. `GET /api/v1/service/log` |


### opal-listen

Wakewords, speech-to-text, intent recognition, and slot extraction, for people tired of saying "turn on the kitchen lights" at 2 AM.

#### Typer command tree

```text
opal listen
├── wakeword              list | add | show | update | remove
├── intent                list | add | show | update | remove
├── intent-phrase         list | add | remove
├── slot                  list | add | show | update | remove
├── slot-value            list | add | remove
├── slot-value-alias      list | add | remove
├── profile               list | add | show | update | remove | activate
├── config
│   ├── save                [--output FILE]
│   ├── load                [--file FILE]
│   └── validate            [--file FILE]
├── config-setting          list | show | set | remove
├── recognition           test-text | test-audio | start | stop | status | stream
├── failed-utterance      list | add | show | update | remove
├── performance           last | summary | history
└── service               start | stop | log
```

#### REST tree

```text
/api/v1
├── /wakeword/                              GET, POST
│   └── /{wakeword_id}                      GET, PATCH, DELETE
├── /intent/                                GET, POST
│   └── /{intent_id}                        GET, PATCH, DELETE
│       └── /phrase                         GET, POST
│           └── /{phrase_id}                DELETE
├── /slot/                                  GET, POST
│   └── /{slot_id}                          GET, PATCH, DELETE
│       └── /value                          GET, POST
│           └── /{value_id}                 DELETE
│               └── /alias                  GET, POST
│                   └── /{alias_id}         DELETE
├── /profile/                               GET, POST
│   └── /{profile_id}                       GET, PATCH, DELETE
│       └── /activate                       POST
├── /recognition
│   ├── /test_text                          POST
│   ├── /test_audio                         POST
│   ├── /start                              POST
│   ├── /stop                               POST
│   ├── /status                             GET
│   └── /stream                             GET
├── /failed_utterance/                      GET, POST
│   └── /{failed_utterance_id}              GET, PATCH, DELETE
├── /performance
│   ├── /last                               GET
│   ├── /summary                            GET
│   └── /history                            GET
├── /config
│   ├── /save                               POST
│   ├── /load                               POST
│   ├── /validate                           POST
│   └── /setting/                           GET
│       └── /{key}                          GET, PUT, DELETE
├── /service
│   ├── /start                              POST
│   ├── /stop                               POST
│   └── /log                                GET
```

#### Commands

| COMMAND | OPTIONS | DESCRIPTION |
|---|---|---|
| `opal listen wakeword list` | — | List Wakewords. `GET /api/v1/wakeword/` |
| `opal listen wakeword add` | `--if-match ETAG`, `--name TEXT`, `--enabled/--no-enabled`, `--confidence-threshold FLOAT` | Create Wakeword. `POST /api/v1/wakeword/` |
| `opal listen wakeword show` | `<wakeword_id>` | Get Wakeword. `GET /api/v1/wakeword/{wakeword_id}` |
| `opal listen wakeword update` | `<wakeword_id>`, `--if-match ETAG`, `--name TEXT`, `--enabled/--no-enabled`, `--confidence-threshold FLOAT` | Update Wakeword. `PATCH /api/v1/wakeword/{wakeword_id}` |
| `opal listen wakeword remove` | `<wakeword_id>`, `--if-match ETAG` | Delete Wakeword. `DELETE /api/v1/wakeword/{wakeword_id}` |
| `opal listen intent list` | — | List Intents. `GET /api/v1/intent/` |
| `opal listen intent add` | `--if-match ETAG`, `--name TEXT`, `--description TEXT`, `--enabled/--no-enabled`, `--confidence-threshold FLOAT`, `--phrases JSON` | Create Intent. `POST /api/v1/intent/` |
| `opal listen intent show` | `<intent_id>` | Get Intent. `GET /api/v1/intent/{intent_id}` |
| `opal listen intent update` | `<intent_id>`, `--if-match ETAG`, `--name TEXT`, `--description TEXT`, `--enabled/--no-enabled`, `--confidence-threshold FLOAT` | Update Intent. `PATCH /api/v1/intent/{intent_id}` |
| `opal listen intent remove` | `<intent_id>`, `--if-match ETAG` | Delete Intent. `DELETE /api/v1/intent/{intent_id}` |
| `opal listen intent-phrase list` | `<intent_id>` | List Phrases. `GET /api/v1/intent/{intent_id}/phrase` |
| `opal listen intent-phrase add` | `<intent_id>`, `--if-match ETAG`, `--phrase TEXT` | Add Phrase. `POST /api/v1/intent/{intent_id}/phrase` |
| `opal listen intent-phrase remove` | `<intent_id>`, `<phrase_id>`, `--if-match ETAG` | Delete Phrase. `DELETE /api/v1/intent/{intent_id}/phrase/{phrase_id}` |
| `opal listen slot list` | — | List Slots. `GET /api/v1/slot/` |
| `opal listen slot add` | `--if-match ETAG`, `--name TEXT`, `--slot-type TEXT`, `--description TEXT` | Create Slot. `POST /api/v1/slot/` |
| `opal listen slot show` | `<slot_id>` | Get Slot. `GET /api/v1/slot/{slot_id}` |
| `opal listen slot update` | `<slot_id>`, `--if-match ETAG`, `--name TEXT`, `--slot-type TEXT`, `--description TEXT` | Update Slot. `PATCH /api/v1/slot/{slot_id}` |
| `opal listen slot remove` | `<slot_id>`, `--if-match ETAG` | Delete Slot. `DELETE /api/v1/slot/{slot_id}` |
| `opal listen slot-value list` | `<slot_id>` | List Slot Values. `GET /api/v1/slot/{slot_id}/value` |
| `opal listen slot-value add` | `<slot_id>`, `--if-match ETAG`, `--value TEXT` | Add Slot Value. `POST /api/v1/slot/{slot_id}/value` |
| `opal listen slot-value remove` | `<slot_id>`, `<value_id>`, `--if-match ETAG` | Delete Slot Value. `DELETE /api/v1/slot/{slot_id}/value/{value_id}` |
| `opal listen slot-value-alias list` | `<slot_id>`, `<value_id>` | List Aliases. `GET /api/v1/slot/{slot_id}/value/{value_id}/alias` |
| `opal listen slot-value-alias add` | `<slot_id>`, `<value_id>`, `--if-match ETAG`, `--alias TEXT` | Add Alias. `POST /api/v1/slot/{slot_id}/value/{value_id}/alias` |
| `opal listen slot-value-alias remove` | `<slot_id>`, `<value_id>`, `<alias_id>`, `--if-match ETAG` | Delete Alias. `DELETE /api/v1/slot/{slot_id}/value/{value_id}/alias/{alias_id}` |
| `opal listen profile list` | — | List profiles. `GET /api/v1/profile/` |
| `opal listen profile add` | `--if-match ETAG`, `--file FILE`, `--name TEXT`, `--description TEXT`, `--is-active/--no-is-active`, `--shared FILE`, `--module FILE` | Create profile. `POST /api/v1/profile/` |
| `opal listen profile show` | `<profile_id>` | Get profile. `GET /api/v1/profile/{profile_id}` |
| `opal listen profile update` | `<profile_id>`, `--if-match ETAG`, `--file FILE`, `--name TEXT`, `--description TEXT`, `--is-active/--no-is-active`, `--shared FILE`, `--module FILE` | Update profile. `PATCH /api/v1/profile/{profile_id}` |
| `opal listen profile remove` | `<profile_id>`, `--if-match ETAG` | Delete profile. `DELETE /api/v1/profile/{profile_id}` |
| `opal listen profile activate` | `<profile_id>`, `--if-match ETAG` | Activate profile. `POST /api/v1/profile/{profile_id}/activate` |
| `opal listen config save` | `--output FILE` | Save snapshot to managed store or file. `POST /api/v1/config/save` |
| `opal listen config load` | `--file FILE` | Load managed or file snapshot atomically. `POST /api/v1/config/load` |
| `opal listen config validate` | `--file FILE` | Validate live config or a file snapshot. `POST /api/v1/config/validate` |
| `opal listen config-setting list` | — | List settings. `GET /api/v1/config/setting/` |
| `opal listen config-setting show` | `<key>` | Get setting. `GET /api/v1/config/setting/{key}` |
| `opal listen config-setting set` | `<key>`, `--value VALUE` | Set setting override. `PUT /api/v1/config/setting/{key}` |
| `opal listen config-setting remove` | `<key>` | Remove setting override. `DELETE /api/v1/config/setting/{key}` |
| `opal listen recognition test-text` | `--save-log/--no-save-log`, `--text TEXT` | Run text through intent matching and slot extraction (never published). `POST /api/v1/recognition/test_text` |
| `opal listen recognition test-audio` | `<file>`, `--save-log/--no-save-log`, `--require-wakeword/--no-require-wakeword` | Run an audio file through wakeword, STT and intent matching (never published). `POST /api/v1/recognition/test_audio` |
| `opal listen recognition start` | — | Start the live microphone pipeline. `POST /api/v1/recognition/start` |
| `opal listen recognition stop` | — | Stop the live microphone pipeline. `POST /api/v1/recognition/stop` |
| `opal listen recognition status` | — | Show live pipeline state and metrics. `GET /api/v1/recognition/status` |
| `opal listen recognition stream` | `--debug/--no-debug` | Stream live recognition results (SSE, live-only). `GET /api/v1/recognition/stream` |
| `opal listen failed-utterance list` | `--reviewed/--no-reviewed`, `--promoted/--no-promoted`, `--limit INT` | List Failed Utterances. `GET /api/v1/failed_utterance/` |
| `opal listen failed-utterance add` | `--transcript TEXT`, `--expected-intent TEXT`, `--notes TEXT`, `--recognition-log-id ID` | Create Failed Utterance. `POST /api/v1/failed_utterance/` |
| `opal listen failed-utterance show` | `<failed_utterance_id>` | Get Failed Utterance. `GET /api/v1/failed_utterance/{failed_utterance_id}` |
| `opal listen failed-utterance update` | `<failed_utterance_id>`, `--expected-intent TEXT`, `--notes TEXT`, `--reviewed/--no-reviewed`, `--promoted-to-phrase/--no-promoted-to-phrase` | Update Failed Utterance. `PATCH /api/v1/failed_utterance/{failed_utterance_id}` |
| `opal listen failed-utterance remove` | `<failed_utterance_id>` | Delete Failed Utterance. `DELETE /api/v1/failed_utterance/{failed_utterance_id}` |
| `opal listen performance last` | — | Get Last Performance. `GET /api/v1/performance/last` |
| `opal listen performance summary` | `--limit INT` | Get Performance Summary. `GET /api/v1/performance/summary` |
| `opal listen performance history` | `--limit INT` | Get Performance History. `GET /api/v1/performance/history` |
| `opal listen service start` | `--append/--no-append` | Start service. `POST /api/v1/service/start` |
| `opal listen service stop` | — | Stop service. `POST /api/v1/service/stop` |
| `opal listen service log` | `--lines INT` | Tail service log. `GET /api/v1/service/log` |


### opal-look

Visual observation: optional engine discovery, engine-owned models, single-image prediction, compute hardware, and ephemeral RTSP streams with SSE metadata, MJPEG video, JPEG snapshots, and per-stream metrics. Video-only streams run with zero installed engines; detection streams and `predict` always select an engine and model explicitly. Stream source credentials are redacted from every response, event, log, and error.

#### Typer command tree

```text
opal look
├── engine                list | show | discover | capabilities | update
├── model                 list | show | load | unload
├── predict               image
├── hardware              list | show
├── stream                start | list | show | stop | watch | watch-video | snapshot | metrics
├── profile               list | add | show | update | remove | activate
├── config
│   ├── save                [--output FILE]
│   ├── load                [--file FILE]
│   └── validate            [--file FILE]
├── config-setting          list | show | set | remove
└── service               start | stop | log
```

#### REST tree

```text
/api/v1
├── /engine/                                GET
│   ├── /discover                           POST
│   └── /{engine_id}                        GET, PATCH
│       └── /capabilities                   GET
├── /model/                                 GET
│   └── /{model_id}                         GET
│       ├── /load                           POST
│       └── /unload                         POST
├── /predict                                POST
├── /hardware/                              GET
│   └── /{device_id}                        GET
├── /stream/                                GET, POST
│   └── /{stream_id}                        GET
│       ├── /stop                           POST
│       ├── /events                         GET (SSE)
│       ├── /video                          GET (MJPEG)
│       ├── /snapshot                       GET
│       └── /metrics                        GET
├── /profile/                               GET, POST
│   └── /{profile_id}                       GET, PATCH, DELETE
│       └── /activate                       POST
├── /config
│   ├── /save                               POST
│   ├── /load                               POST
│   ├── /validate                           POST
│   └── /setting/                           GET
│       └── /{key}                          GET, PUT, DELETE
└── /service
    ├── /start                              POST
    ├── /stop                               POST
    └── /log                                GET
```

#### Commands

| COMMAND | OPTIONS | DESCRIPTION |
|---|---|---|
| `opal look engine list` | — | List discovered engines. `GET /api/v1/engine/` |
| `opal look engine show` | `<engine_id>` | Get engine. `GET /api/v1/engine/{engine_id}` |
| `opal look engine discover` | — | Trigger engine discovery. `POST /api/v1/engine/discover` |
| `opal look engine capabilities` | `<engine_id>` | Inspect engine capabilities and accepted options. `GET /api/v1/engine/{engine_id}/capabilities` |
| `opal look engine update` | `<engine_id>`, `--if-match ETAG`, `--enabled/--no-enabled`, `--options JSON` | Update engine. `PATCH /api/v1/engine/{engine_id}` |
| `opal look model list` | `--engine-id ID` | List engine-owned models. `GET /api/v1/model/` |
| `opal look model show` | `<model_id>` | Get model. `GET /api/v1/model/{model_id}` |
| `opal look model load` | `<model_id>` | Load a model into its engine. `POST /api/v1/model/{model_id}/load` |
| `opal look model unload` | `<model_id>` | Unload a model from its engine. `POST /api/v1/model/{model_id}/unload` |
| `opal look predict image` | `--engine-id ID`, `--model-id ID`, `--source PATH`, `--confidence FLOAT`, `--device-id ID`, `--include-native/--no-include-native` | Detect objects in a single image. `POST /api/v1/predict` |
| `opal look hardware list` | — | List compute devices. `GET /api/v1/hardware/` |
| `opal look hardware show` | `<device_id>` | Get device details. `GET /api/v1/hardware/{device_id}` |
| `opal look stream start` | `--source URI`, `--engine-id ID`, `--model-id ID`, `--confidence FLOAT`, `--device-id ID`, `--annotate/--no-annotate`, `--buffer-policy [drop_oldest|drop_newest|block]`, `--buffer-size INT`, `--idempotency-key KEY` | Start a video or detection stream (202). `POST /api/v1/stream/` |
| `opal look stream list` | — | List streams. `GET /api/v1/stream/` |
| `opal look stream show` | `<stream_id>` | Get stream status with a redacted source. `GET /api/v1/stream/{stream_id}` |
| `opal look stream stop` | `<stream_id>` | Stop a stream and release its resources. `POST /api/v1/stream/{stream_id}/stop` |
| `opal look stream watch` | `<stream_id>` | Follow stream metadata and detection events over SSE. `GET /api/v1/stream/{stream_id}/events` |
| `opal look stream watch-video` | `<stream_id>`, `--annotated/--no-annotated`, `--output PATH` | Watch the live MJPEG feed. `GET /api/v1/stream/{stream_id}/video` |
| `opal look stream snapshot` | `<stream_id>`, `--annotated/--no-annotated`, `--output PATH` | Capture the current frame as JPEG. `GET /api/v1/stream/{stream_id}/snapshot` |
| `opal look stream metrics` | `<stream_id>` | Per-stream counters and latency. `GET /api/v1/stream/{stream_id}/metrics` |
| `opal look config save` | `--output FILE` | Save snapshot to managed store or file. `POST /api/v1/config/save` |
| `opal look config load` | `--file FILE` | Load managed or file snapshot atomically. `POST /api/v1/config/load` |
| `opal look config validate` | `--file FILE` | Validate live config or a file snapshot. `POST /api/v1/config/validate` |
| `opal look config-setting list` | — | List settings. `GET /api/v1/config/setting/` |
| `opal look config-setting show` | `<key>` | Get setting. `GET /api/v1/config/setting/{key}` |
| `opal look config-setting set` | `<key>`, `--value VALUE` | Set setting override. `PUT /api/v1/config/setting/{key}` |
| `opal look config-setting remove` | `<key>` | Remove setting override. `DELETE /api/v1/config/setting/{key}` |
| `opal look profile list` | — | List profiles. `GET /api/v1/profile/` |
| `opal look profile add` | `--if-match ETAG`, `--file FILE`, `--name TEXT`, `--description TEXT`, `--is-active/--no-is-active`, `--shared FILE`, `--module FILE` | Create profile. `POST /api/v1/profile/` |
| `opal look profile show` | `<profile_id>` | Get profile. `GET /api/v1/profile/{profile_id}` |
| `opal look profile update` | `<profile_id>`, `--if-match ETAG`, `--file FILE`, `--name TEXT`, `--description TEXT`, `--is-active/--no-is-active`, `--shared FILE`, `--module FILE` | Update profile. `PATCH /api/v1/profile/{profile_id}` |
| `opal look profile remove` | `<profile_id>`, `--if-match ETAG` | Delete profile. `DELETE /api/v1/profile/{profile_id}` |
| `opal look profile activate` | `<profile_id>`, `--if-match ETAG` | Activate profile. `POST /api/v1/profile/{profile_id}/activate` |
| `opal look service start` | `--append/--no-append` | Start service. `POST /api/v1/service/start` |
| `opal look service stop` | — | Stop service. `POST /api/v1/service/stop` |
| `opal look service log` | `--lines INT` | Tail service log. `GET /api/v1/service/log` |

### opal-think

Bounded reasoning tasks over configured models. Think can discover and execute actions registered in Bus, but it cannot administer them.

#### Typer command tree

```text
opal think
├── task                  list | add | show | watch | cancel
├── session               list | add | show | remove
├── model                 list | show
├── profile               list | add | show | update | remove | activate
├── config
│   ├── save                [--output FILE]
│   ├── load                [--file FILE]
│   └── validate            [--file FILE]
├── config-setting          list | show | set | remove
└── service               start | stop | log
```

#### REST tree

```text
/api/v1
├── /task/                                  GET, POST
│   └── /{task_id}                          GET
│       ├── /stream                         GET
│       └── /cancel                         POST
├── /session/                               GET, POST
│   └── /{session_id}                       GET, DELETE
├── /model/                                 GET
│   └── /{model_id}                         GET
├── /profile/                               GET, POST
│   └── /{profile_id}                       GET, PATCH, DELETE
│       └── /activate                       POST
├── /config
│   ├── /save                               POST
│   ├── /load                               POST
│   ├── /validate                           POST
│   └── /setting/                           GET
│       └── /{key}                          GET, PUT, DELETE
├── /service
│   ├── /start                              POST
│   ├── /stop                               POST
│   └── /log                                GET
```

#### Commands

| COMMAND | OPTIONS | DESCRIPTION |
|---|---|---|
| `opal think task list` | `--status [queued\|running\|completed\|failed\|cancelled\|timed_out]`, `--session-id ID`, `--limit INT` | List retained tasks. `GET /api/v1/task/` |
| `opal think task add` | `--prompt TEXT`, `--idempotency-key KEY`, `--session-id ID`, `--persona TEXT`, `--model-id ID`, `--max-steps INT`, `--timeout-seconds INT` | Create task. `POST /api/v1/task/` |
| `opal think task show` | `<task_id>` | Show task. `GET /api/v1/task/{task_id}` |
| `opal think task watch` | `<task_id>` | Watch task output and progress. `GET /api/v1/task/{task_id}/stream` |
| `opal think task cancel` | `<task_id>` | Request task cancellation. `POST /api/v1/task/{task_id}/cancel` |
| `opal think session list` | `--limit INT` | List sessions. `GET /api/v1/session/` |
| `opal think session add` | `--title TEXT` | Add session. `POST /api/v1/session/` |
| `opal think session show` | `<session_id>` | Show session. `GET /api/v1/session/{session_id}` |
| `opal think session remove` | `<session_id>` | Remove session. `DELETE /api/v1/session/{session_id}` |
| `opal think model list` | — | List available and known models. `GET /api/v1/model/` |
| `opal think model show` | `<model_id>` | Show model. `GET /api/v1/model/{model_id}` |
| `opal think profile list` | — | List profiles. `GET /api/v1/profile/` |
| `opal think profile add` | `--if-match ETAG`, `--file FILE`, `--name TEXT`, `--description TEXT`, `--is-active/--no-is-active`, `--shared FILE`, `--module FILE` | Create profile. `POST /api/v1/profile/` |
| `opal think profile show` | `<profile_id>` | Get profile. `GET /api/v1/profile/{profile_id}` |
| `opal think profile update` | `<profile_id>`, `--if-match ETAG`, `--file FILE`, `--name TEXT`, `--description TEXT`, `--is-active/--no-is-active`, `--shared FILE`, `--module FILE` | Update profile. `PATCH /api/v1/profile/{profile_id}` |
| `opal think profile remove` | `<profile_id>`, `--if-match ETAG` | Delete profile. `DELETE /api/v1/profile/{profile_id}` |
| `opal think profile activate` | `<profile_id>`, `--if-match ETAG` | Activate profile. `POST /api/v1/profile/{profile_id}/activate` |
| `opal think config save` | `--output FILE` | Save snapshot to managed store or file. `POST /api/v1/config/save` |
| `opal think config load` | `--file FILE` | Load managed or file snapshot atomically. `POST /api/v1/config/load` |
| `opal think config validate` | `--file FILE` | Validate live config or a file snapshot. `POST /api/v1/config/validate` |
| `opal think config-setting list` | — | List settings. `GET /api/v1/config/setting/` |
| `opal think config-setting show` | `<key>` | Get setting. `GET /api/v1/config/setting/{key}` |
| `opal think config-setting set` | `<key>`, `--value VALUE` | Set setting override. `PUT /api/v1/config/setting/{key}` |
| `opal think config-setting remove` | `<key>` | Remove setting override. `DELETE /api/v1/config/setting/{key}` |
| `opal think service start` | `--append/--no-append` | Start service. `POST /api/v1/service/start` |
| `opal think service stop` | — | Stop service. `POST /api/v1/service/stop` |
| `opal think service log` | `--lines INT` | Tail service log. `GET /api/v1/service/log` |

### opal-bus

Event publication, rule routing, and registered shell, HTTP, and Python actions. A `202` here means "admitted", never "delivered"; the bus is best effort and proud of it.

#### Typer command tree

```text
opal bus
├── event                 list | publish | clear | show | remove
├── topic                 list
├── execution             list | show
├── rule                  list | add | show | update | remove | test
├── action                list | add | show | update | remove | execute
├── profile               list | add | show | update | remove | activate
├── config
│   ├── save                [--output FILE]
│   ├── load                [--file FILE]
│   └── validate            [--file FILE]
├── config-setting          list | show | set | remove
└── service               start | stop | log
```

#### REST tree

```text
/api/v1
├── /event/                                 GET, POST, DELETE
│   └── /{event_id}                         GET, DELETE
├── /topic/                                 GET
├── /rule/                                  GET, POST
│   └── /{rule_id}                          GET, PATCH, DELETE
│       └── /test                           POST
├── /action/                                GET, POST
│   └── /{action_id}                        GET, PATCH, DELETE
│       └── /execute                        POST
├── /execution/                             GET
│   └── /{execution_id}                     GET
├── /profile/                               GET, POST
│   └── /{profile_id}                       GET, PATCH, DELETE
│       └── /activate                       POST
├── /config
│   ├── /save                               POST
│   ├── /load                               POST
│   ├── /validate                           POST
│   └── /setting/                           GET
│       └── /{key}                          GET, PUT, DELETE
├── /service
│   ├── /start                              POST
│   ├── /stop                               POST
│   └── /log                                GET
```

#### Commands

| COMMAND | OPTIONS | DESCRIPTION |
|---|---|---|
| `opal bus event list` | `--limit INT`, `--topic TEXT`, `--source TEXT`, `--from ISO`, `--to ISO` | List stored events. `GET /api/v1/event/` |
| `opal bus event publish` | `--id ID`, `--topic TEXT`, `--source TEXT`, `--timestamp ISO`, `--data JSON` | Publish an event (202 means admitted, not delivered). `POST /api/v1/event/` |
| `opal bus event clear` | — | Clear all stored events. `DELETE /api/v1/event/` |
| `opal bus event show` | `<event_id>` | Get stored event. `GET /api/v1/event/{event_id}` |
| `opal bus event remove` | `<event_id>` | Delete stored event. `DELETE /api/v1/event/{event_id}` |
| `opal bus topic list` | — | List observed topics. `GET /api/v1/topic/` |
| `opal bus rule list` | — | List rules. `GET /api/v1/rule/` |
| `opal bus rule add` | `--if-match ETAG`, `--id ID`, `--enabled/--no-enabled`, `--topic TEXT`, `--conditions JSON`, `--actions JSON` | Create rule. `POST /api/v1/rule/` |
| `opal bus rule show` | `<rule_id>` | Get rule. `GET /api/v1/rule/{rule_id}` |
| `opal bus rule update` | `<rule_id>`, `--if-match ETAG`, `--enabled/--no-enabled`, `--topic TEXT`, `--conditions JSON`, `--actions JSON` | Partially update rule. `PATCH /api/v1/rule/{rule_id}` |
| `opal bus rule remove` | `<rule_id>`, `--if-match ETAG` | Delete rule. `DELETE /api/v1/rule/{rule_id}` |
| `opal bus rule test` | `<rule_id>`, `--event JSON` | Evaluate rule without execution. `POST /api/v1/rule/{rule_id}/test` |
| `opal bus action list` | — | List actions. `GET /api/v1/action/` |
| `opal bus action add` | `--if-match ETAG`, `--id ID`, `--type [shell\|http\|python]`, `--enabled/--no-enabled`, `--description TEXT`, `--input-schema JSON`, `--keywords JSON`, `--suggested-prompts JSON`, `--mode [exec\|sh\|bash\|cmd\|powershell]`, `--executable PATH`, `--script-path PATH`, `--args JSON`, `--stdin [event_json\|none]`, `--timeout-seconds INT`, `--method [GET\|POST\|PUT\|PATCH\|DELETE]`, `--url URL`, `--headers JSON`, `--body JSON`, `--body-mode [template\|event_json\|none]`, `--module TEXT`, `--function TEXT` | Create action. `POST /api/v1/action/` |
| `opal bus action show` | `<action_id>` | Get action. `GET /api/v1/action/{action_id}` |
| `opal bus action update` | `<action_id>`, `--if-match ETAG`, `--enabled/--no-enabled`, `--mode [exec\|sh\|bash\|cmd\|powershell]`, `--executable PATH`, `--script-path PATH`, `--args JSON`, `--stdin [event_json\|none]`, `--timeout-seconds INT`, `--description TEXT`, `--input-schema JSON`, `--keywords JSON`, `--suggested-prompts JSON`, `--method [GET\|POST\|PUT\|PATCH\|DELETE]`, `--url URL`, `--headers JSON`, `--body JSON`, `--body-mode [template\|event_json\|none]`, `--module TEXT`, `--function TEXT` | Partially update action. `PATCH /api/v1/action/{action_id}` |
| `opal bus action remove` | `<action_id>`, `--if-match ETAG` | Delete unused action. `DELETE /api/v1/action/{action_id}` |
| `opal bus action execute` | `<action_id>`, `--event JSON` | Execute registered action manually. `POST /api/v1/action/{action_id}/execute` |
| `opal bus execution list` | `--status TEXT`, `--rule-id ID`, `--action-id ID`, `--event-id ID`, `--limit INT` | List executions. `GET /api/v1/execution/` |
| `opal bus execution show` | `<execution_id>` | Get execution result. `GET /api/v1/execution/{execution_id}` |
| `opal bus profile list` | — | List profiles. `GET /api/v1/profile/` |
| `opal bus profile add` | `--if-match ETAG`, `--file FILE`, `--name TEXT`, `--description TEXT`, `--is-active/--no-is-active`, `--shared FILE`, `--module FILE` | Create profile. `POST /api/v1/profile/` |
| `opal bus profile show` | `<profile_id>` | Get profile. `GET /api/v1/profile/{profile_id}` |
| `opal bus profile update` | `<profile_id>`, `--if-match ETAG`, `--file FILE`, `--name TEXT`, `--description TEXT`, `--is-active/--no-is-active`, `--shared FILE`, `--module FILE` | Update profile. `PATCH /api/v1/profile/{profile_id}` |
| `opal bus profile remove` | `<profile_id>`, `--if-match ETAG` | Delete profile. `DELETE /api/v1/profile/{profile_id}` |
| `opal bus profile activate` | `<profile_id>`, `--if-match ETAG` | Activate profile. `POST /api/v1/profile/{profile_id}/activate` |
| `opal bus config save` | `--output FILE` | Save snapshot to managed store or file. `POST /api/v1/config/save` |
| `opal bus config load` | `--file FILE` | Load managed or file snapshot atomically. `POST /api/v1/config/load` |
| `opal bus config validate` | `--file FILE` | Validate live config or a file snapshot. `POST /api/v1/config/validate` |
| `opal bus config-setting list` | — | List settings. `GET /api/v1/config/setting/` |
| `opal bus config-setting show` | `<key>` | Get setting. `GET /api/v1/config/setting/{key}` |
| `opal bus config-setting set` | `<key>`, `--value VALUE` | Set setting override. `PUT /api/v1/config/setting/{key}` |
| `opal bus config-setting remove` | `<key>` | Remove setting override. `DELETE /api/v1/config/setting/{key}` |

| `opal bus service start` | `--append/--no-append` | Start service. `POST /api/v1/service/start` |
| `opal bus service stop` | — | Stop service. `POST /api/v1/service/stop` |
| `opal bus service log` | `--lines INT` | Tail service log. `GET /api/v1/service/log` |


---

---

## Part 2: Usecases

One-liners per service. Each one calls only the service it is filed under, with no shell logic.

<a id="opal-say-usecases"></a>

### opal-say

**1. Say something out loud, right now.**

```bash
opal say generate speech --text "The build is green. I repeat, the build is green. This is not a drill."
```

**2. Save a greeting as a WAV file.**

```bash
opal say generate speech --text "Welcome to the museum. Please do not lick the exhibits." --output welcome.wav
```

**3. Pick a specific voice.**

```bash
opal say generate speech --text "Tea is served in the library." --voice-id en-gb-alan-low
```

**4. Speak as a persona — a plain name the service interprets.**

```bash
opal say generate speech --text "Good evening. I will be your narrator." --persona vox
```

**5. Slow down for the people in the back.**

```bash
opal say generate speech --text "Your verification code is four, seven, one, nine." --speed 0.8
```

**6. Use an indoor voice.**

```bash
opal say generate speech --text "The baby is finally asleep. Nobody move." --volume 0.3
```

**7. Produce raw 16 kHz PCM for a telephony system.**

```bash
opal say generate speech --text "Please hold. Your call is important to us, allegedly." --output-format pcm --sample-rate 16000 --output hold.pcm
```

**8. Stream a whole chapter as it is synthesized instead of waiting for the end.**

```bash
opal say generate stream-speech --text @chapter-one.txt
```

**9. See which engines the host has installed.**

```bash
opal say engine list
```

**10. Check that an engine can run before blaming the voice.**

```bash
opal say engine validate piper
```

**11. Put a misbehaving engine in time-out without uninstalling it.**

```bash
opal say engine update kokoro --no-enabled
```

**12. Register a voice model that already lives on disk.**

```bash
opal say voice add --voice-id en-us-lessac-medium --name "Lessac (US)" --engine-id piper --engine-voice-ref /opt/piper/voices/en_US-lessac-medium.onnx --language en-US
```

**13. Confirm that a voice's engine and files resolve.**

```bash
opal say voice validate en-us-lessac-medium
```

**14. Audition a voice with a pangram.**

```bash
opal say voice test en-us-lessac-medium --text "Sphinx of black quartz, judge my vow."
```

**15. List the enabled British voices.**

```bash
opal say voice list --language en-GB --enabled
```

**16. Create a bedtime profile: slower, quieter, kinder.**

```bash
cat > bedtime-compartment.yaml <<'EOF'
voice_id: en-gb-alan-low
speed: 0.85
volume: 0.4
EOF
opal say profile add --name bedtime --description "Slow and quiet for after dark" --module bedtime-compartment.yaml
```

**17. Make that profile the default for every request that does not say otherwise.**

```bash
opal say profile activate 2
```

**18. Ask for a named persona — the string alone is the whole contract.**

```bash
opal say generate speech --text "Welcome back. Shall I continue where we left off?" --persona vox
```

**19. Export the whole configuration before you start experimenting.**

```bash
opal say config save --output say-config.yaml
```

<a id="opal-listen-usecases"></a>

### opal-listen

**1. Tail the service log before accusing the software of deafness.**

```bash
opal listen service log  # capture pipeline messages and device errors
```

**2. Register a wakeword with a stricter threshold.**

```bash
opal listen wakeword add --name "hey opal" --confidence-threshold 0.85
```

**3. Create an intent with its first training phrases.**

```bash
opal listen intent add --name lights.turn_on --description "Turn on the lights" --phrases '["turn on the lights","lights on","let there be light"]'
```

**4. Teach an existing intent one more way to say it.**

```bash
opal listen intent-phrase add 1 --phrase "illuminate the room"
```

**5. Create a slot for room names.**

```bash
opal listen slot add --name room --slot-type list --description "Rooms in the house"
```

**6. Add a canonical value to the slot.**

```bash
opal listen slot-value add 1 --value kitchen
```

**7. Give that value a nickname people actually use.**

```bash
opal listen slot-value-alias add 1 1 --alias "the galley"
```

**8. Test a sentence against intents and slots without making a sound.**

```bash
opal listen recognition test-text --text "turn on the lights in the galley"
```

**9. Run a recording through the full pipeline, wakeword included.**

```bash
opal listen recognition test-audio kitchen-lights.wav --require-wakeword
```

**10. Try a silly sentence without cluttering the recognition log.**

```bash
opal listen recognition test-text --text "what is the airspeed velocity of an unladen swallow" --no-save-log
```

**11. Start listening on the live microphone.**

```bash
opal listen recognition start
```

**12. Watch live results, with debug detail, as they happen.**

```bash
opal listen recognition stream --debug
```

**13. Check pipeline state, queue depth, and dropped audio.**

```bash
opal listen recognition status
```

**14. Review the ten most recent misses nobody has looked at.**

```bash
opal listen failed-utterance list --no-reviewed --limit 10
```

**15. Turn a miss into a training phrase and a regression case in one move.**

```bash
opal listen failed-utterance promote 7 --intent-id lights.turn_on --create-regression
```

**16. Pin down expected behavior with a regression case.**

```bash
opal listen regression add --name "galley lights" --phrase "turn on the lights in the galley" --expected-intent lights.turn_on --expected-slots '{"room":"kitchen"}'
```

**17. Run the regression suite before you ship that "small tweak".**

```bash
opal listen regression run
```

**18. See where the milliseconds go.**

```bash
opal listen performance summary --limit 50
```

**19. Create a night profile that only understands light switches.**

```bash
cat > night-compartment.yaml <<'EOF'
wakeword_names: ["hey opal"]
enabled_intents: ["lights.turn_on", "lights.turn_off"]
EOF
opal listen profile add --name night-mode --module night-compartment.yaml
```

**20. Allow live microphone matches to be published as events.**

```bash
opal listen config-setting set --name event_publication_enabled --value true
```

<a id="opal-look-usecases"></a>

### opal-look

**1. See which inference engines the host offers.**

```bash
opal look engine list
opal look engine discover
```

**2. Inspect an engine's accepted options.**

```bash
opal look engine capabilities yolo
```

**3. List the models an engine owns.**

```bash
opal look model list --engine-id yolo
```

**4. Load a model for inference.**

```bash
opal look model load yolo11n
```

**5. Detect objects in a photo.**

```bash
opal look predict image --engine-id yolo --model-id yolo11n --source driveway.jpg
```

**6. Start a plain video stream — no engine needed.**

```bash
opal look stream start --source rtsp://192.168.1.40:554/stream1
```

**7. Watch the live feed.**

```bash
opal look stream watch-video str-42 --output front.mjpeg
```

**8. Grab the current frame as a JPEG.**

```bash
opal look stream snapshot str-42 --output front.jpg
```

**9. Turn on detection for the same camera.**

```bash
opal look stream start --source rtsp://192.168.1.40:554/stream1 --engine-id yolo --model-id yolo11n --annotate
```

**10. Follow detection events as they arrive.**

```bash
opal look stream watch str-43
```

**11. Watch the annotated feed.**

```bash
opal look stream watch-video str-43 --annotated --output detect.mjpeg
```

**12. Check a stream's counters and latency.**

```bash
opal look stream metrics str-43
```

**13. Stop a stream and release the camera.**

```bash
opal look stream stop str-43
```

**14. See what compute the service can use.**

```bash
opal look hardware list
```

**15. Make a stream start retry-safe.**

```bash
opal look stream start --source rtsp://192.168.1.40:554/stream1 --idempotency-key front-cam-2026-11-10
```

<a id="opal-think-usecases"></a>

### opal-think

**1. Ask a question and get the answer.**

```bash
opal think task add --prompt "Why is the sky blue? One sentence, no poetry."
```

**2. See which models are available right now.**

```bash
opal think model list
```

**3. Ask a specific model.**

```bash
opal think task add --prompt "Explain ETags to a golden retriever." --model-id ollama:llama3.2
```

**4. Submit a task with a leash: five steps, two minutes.**

```bash
opal think task add --prompt "Summarize the trade-offs between RTSP and MJPEG for home cameras." --max-steps 5 --timeout-seconds 120
```

**5. Watch a task's progress live.**

```bash
opal think task watch tsk-123
```

**6. Read the final, authoritative task record.**

```bash
opal think task show tsk-123
```

**7. Cancel a task that has wandered off.**

```bash
opal think task cancel tsk-123
```

**8. List recent failures.**

```bash
opal think task list --status failed --limit 10
```

**9. Open a session so follow-up questions have context.**

```bash
opal think session add --title "Lisbon trip"
```

**10. Start a conversation in that session.**

```bash
opal think task add --prompt "Plan a three-day trip to Lisbon for someone who hates hills." --session-id ses-lisbon
```

**11. Follow up without repeating yourself.**

```bash
opal think task add --prompt "Swap day two for something indoors; rain is forecast." --session-id ses-lisbon
```

**12. Review every task in the session.**

```bash
opal think task list --session-id ses-lisbon
```

**13. Remove the session and its retained tasks.**

```bash
opal think session remove ses-lisbon
```

**14. Supply facts as structured context.**

```bash
opal think task add --prompt "Which of these temperature readings looks wrong, and why?"
```

**15. Tag a task with evaluation metadata.**

```bash
opal think task add --prompt "What is 17 times 23?"
```

**16. Make a retry-safe submission with an idempotency key.**

```bash
opal think task add --prompt "Draft the nightly status report." --idempotency-key nightly-report-2026-11-10
```

**17. Set the default model.**

```bash
opal think config-setting set --name models.default_id --value '"ollama:llama3.2"'
```

**18. Lower the default step budget.**

```bash
opal think config-setting set --name task.default_max_steps --value 8
```

**19. Change several task limits.**

```bash
opal think config-setting set --name task.max_concurrent --value 2
opal think config-setting set --name task.retention_days --value 14
```

**20. Run a task as a named persona.**

```bash
opal think task add --prompt "Introduce yourself in one sentence." --persona amy
```

<a id="opal-bus-usecases"></a>

### opal-bus

**1. Publish an event.**

```bash
opal bus event publish --topic home.doorbell.pressed --data '{"door":"front"}'
```

**2. Publish a sensor reading with a named source.**

```bash
opal bus event publish --topic garden.soil.moisture --source greenhouse-pi --data '{"bed":"tomatoes","moisture_pct":14.2}'
```

**3. List the five most recent doorbell events.**

```bash
opal bus event list --topic home.doorbell.pressed --limit 5
```

**4. See every topic the service has observed.**

```bash
opal bus topic list
```

**5. Register a shell action that plays a chime.**

```bash
opal bus action add --id ring-bell --type shell --mode exec --executable /usr/bin/aplay --args '["/opt/sounds/ding-dong.wav"]' --stdin none --description "Play the doorbell chime."
```

**6. Register an HTTP action that forwards the whole event to a webhook.**

```bash
opal bus action add --id notify-webhook --type http --method POST --url https://hooks.example.com/opal --body-mode event_json --timeout-seconds 10
```

**7. Register an HTTP action with a templated body.**

```bash
opal bus action add --id log-door --type http --method POST --url https://hooks.example.com/doors --body-mode template --body '{"door":"{{data.door}}","event":"{{event}}"}'
```

**8. Register a Python plugin action.**

```bash
opal bus action add --id process-detection --type python --module opal_plugin --function process_detection --timeout-seconds 30
```

**9. Route doorbell events to the chime.**

```bash
opal bus rule add --id doorbell-chime --topic home.doorbell.pressed --conditions '[]' --actions '["ring-bell"]'
```

**10. Route a whole topic family, but only when a condition holds.**

```bash
opal bus rule add --id dry-tomatoes --topic 'garden.*' --conditions '[{"path":"data.moisture_pct","operator":"lt","value":20}]' --actions '["notify-webhook"]'
```

**11. Dry-run a rule against a sample event; no actions fire.**

```bash
opal bus rule test dry-tomatoes
```

**12. Fire an action by hand and wait for the result.**

```bash
opal bus action execute ring-bell
```

**13. List recent failed executions.**

```bash
opal bus execution list --status failed --limit 20
```

**14. See everything one action has done lately.**

```bash
opal bus execution list --action-id ring-bell --limit 10
```

**15. Disable a rule without deleting it.**

```bash
opal bus rule update dry-tomatoes --no-enabled
```

**16. Tighten an action's timeout.**

```bash
opal bus action update notify-webhook --timeout-seconds 5
```

**17. List recent action executions.**

```bash
opal bus execution list --limit 10  # recent action executions with status
```

**18. Clear the stored event history.**

```bash
opal bus event clear
```

**19. Cap the size of accepted events.**

```bash
opal bus config-setting set max_event_bytes --value 262144 --if-match $ETAG
```

**20. Snapshot the configuration before rewiring the house.**

```bash
opal bus config save
```

---

---

## Part 3: Combined

Fifty recipes that use two or more services. Pipes between `opal` commands are the only shell used.

### Plumbing (do this once)

Most recipes rely on a few shared fixtures. Set them up first.

**Let Think find Bus**, so tasks can discover and execute registered actions:

```bash
opal think config-setting set --name event.base_url --value '"http://127.0.0.1:8080"'
```

**Let Listen publish live matches** to Bus on `opal.listen.intent.match`. Only live microphone matches are published; `test-text` and `test-audio` results never are.

```bash
opal listen config-setting set --name event_publication_enabled --value true
opal listen config-setting set --name event_transport --value '"http"'
```

**Register a `speak` action.** Say returns audio bytes and plays nothing, so an HTTP action that posts to Say would synthesize speech that nobody hears. The `speak` action runs the CLI on the Bus host instead, where `--play` reaches a speaker. Adjust the executable path to wherever `opal` is installed.

```bash
opal bus action add --id speak --type shell --mode exec --executable /usr/local/bin/opal --args '["say","generate","speech","--text","{{data.text}}"]' --stdin none --description "Speak data.text aloud through OPAL Say on this host's speakers." --keywords '["speak","say","announce"]' --input-schema '{"type":"object","properties":{"text":{"type":"string"}},"required":["text"]}'
```

Things to know before you wire anything:

- **Rule topics** are an exact topic or a `prefix.*` pattern. Conditions are ANDed. There are no timers, aggregation, or rule chains.
- **Templates** use `{{data.path}}` or `{{event}}`. A missing path fails the execution with `template_error`.
- **HTTP action destinations** must be on Bus's allowlist.
- **Referenced resources must exist.** Recipes name streams, engines, models, intents, and sessions by ID without always creating them. Part 2 shows how to create each kind.
- **Speech is a Think decision.** Recipes that tell Think to "use the speak action" depend on the model choosing to call it. Read the task record with `opal think task show` when the house stays silent.
- **Payload field names are assumed.** The contracts name the topics (`opal.listen.intent.match`) but do not fix the fields under `data`. These recipes assume Listen publishes its recognition result fields (`data.intent_name`, `data.slot_values`, `data.transcript`) and that republished Look stream events carry the SSE detection payload (`data.detections[0].class_name`). Check a real event before trusting a condition:

```bash
opal bus event list --topic opal.listen.intent.match --limit 1
```

### Voice lab

#### 1. One phrase, every persona

*say + listen.* Generate the same phrase under each persona name you use, then feed every recording to Listen to prove the intent matches regardless of who is talking. Repeat the pair of commands for each persona in the list.

```bash
opal say generate speech --text "hey opal, turn on the lights" --persona vox --output lights-vox.wav
opal say generate speech --text "hey opal, turn on the lights" --persona amy --output lights-amy.wav
opal say generate speech --text "hey opal, turn on the lights" --persona butler --output lights-butler.wav
opal listen recognition test-audio lights-vox.wav --require-wakeword
opal listen recognition test-audio lights-amy.wav --require-wakeword
opal listen recognition test-audio lights-butler.wav --require-wakeword
```

#### 2. Speed sweep

*say + listen.* Find out how fast someone can talk before recognition gives up.

```bash
opal say generate speech --text "hey opal, set a timer for ten minutes" --speed 0.75 --output timer-slow.wav
opal say generate speech --text "hey opal, set a timer for ten minutes" --speed 1.0 --output timer-normal.wav
opal say generate speech --text "hey opal, set a timer for ten minutes" --speed 1.5 --output timer-espresso.wav
opal listen recognition test-audio timer-slow.wav --require-wakeword
opal listen recognition test-audio timer-normal.wav --require-wakeword
opal listen recognition test-audio timer-espresso.wav --require-wakeword
```

#### 3. Paraphrase factory

*think + listen.* Let Think invent a new way to say something and add it straight to the intent's training phrases.

```bash
opal think task add --prompt "Give me one natural way a person might ask to turn on the lights that is not 'turn on the lights'. Reply with the phrase only, lowercase, no punctuation." | opal listen intent-phrase add 1 --phrase -
```

#### 4. Synthetic round trip

*think + say + listen.* Think writes a tricky utterance, Say speaks it, and Listen tries to understand it. No humans were inconvenienced.

```bash
opal think task add --prompt "Write one short, slightly mumbled-sounding way to ask for the kitchen lights to be turned on. Reply with the phrase only." | opal say generate speech - --output tricky.wav
opal listen recognition test-audio tricky.wav
```

#### 5. The miss whisperer

*listen + think.* Hand a failed utterance to Think and ask what the speaker meant.

```bash
opal listen failed-utterance show 7 | opal think task add --prompt "This utterance matched no intent. My intents are lights.turn_on, lights.turn_off, and timer.set. Which one did the speaker most likely mean? Reply with the intent name only."
opal listen failed-utterance promote 7 --intent-id lights.turn_on --create-regression
```

#### 6. Spoken regression report

*listen + think + say.* Run the regression suite and have the result read to you while you get coffee.

```bash
opal listen regression run | opal think task add --prompt "Summarize this regression run in one sentence. Mention the pass rate and name any failing case." | opal say generate speech -
```

#### 7. One persona, two services

*think + say.* A persona is just a string — pass the same name to Think for the reasoning and to Say for the voice, and each service applies its own persona behavior.

```bash
opal think task add --prompt "Introduce yourself as Amy, the ops assistant, in one friendly sentence." --persona amy | opal say generate speech - --persona amy
```

### Eyes on the property

#### 8. Verbally notify me when someone is in my front yard

*look + bus + say.* An inference stream republishes its detections to Bus; Bus routes a person match to Say. There are no zones in this contract, so aim the camera at the yard.

```bash
opal look stream start --source rtsp://192.168.1.40:554/stream1 --engine-id yolo --model-id yolo11n
opal look stream watch str-42 | opal bus event publish --topic yard.detection --source opal-look --data -
opal bus action add --id announce-front-yard --type shell --mode exec --executable /usr/local/bin/opal --args '["say","generate","speech","--text","Heads up. Someone is in the front yard."]' --stdin none --description "Announce a visitor in the front yard."
opal bus rule add --id front-yard-visitor --topic yard.detection --conditions '[{"path":"data.detections[0].class_name","operator":"eq","value":"person"}]' --actions '["announce-front-yard"]'
```

#### 9. What does the camera see?

*look + think + say.* Snapshot a stream, run detection on the frame, and get a spoken one-sentence description.

```bash
opal look stream snapshot str-front --output front.jpg
opal look predict image --engine-id yolo --model-id yolo11n --source front.jpg | opal think task add --prompt "Describe what the camera sees in one plain sentence, using only these detections." | opal say generate speech -
```

#### 10. Package on the porch

*look + bus + say.* A package appears on the porch stream; the house says so. This assumes a model with a `package` class.

```bash
opal look stream start --source rtsp://192.168.1.41:554/stream1 --engine-id yolo --model-id yolo11n
opal look stream watch str-44 | opal bus event publish --topic porch.detection --source opal-look --data -
opal bus action add --id announce-package --type shell --mode exec --executable /usr/local/bin/opal --args '["say","generate","speech","--text","A package has arrived. Act natural."]' --stdin none --description "Announce a delivered package."
opal bus rule add --id package-alert --topic porch.detection --conditions '[{"path":"data.detections[0].class_name","operator":"eq","value":"package"}]' --actions '["announce-package"]'
```

#### 11. The porch visitor

*look + bus + say.* Someone shows up at the porch: keep a frame and let them know, politely.

```bash
opal look stream watch str-porch | opal bus event publish --topic porch.detection --source opal-look --data -
opal bus action add --id snapshot-porch --type shell --mode exec --executable /usr/local/bin/opal --args '["look","stream","snapshot","str-porch","--output","/tmp/porch.jpg"]' --stdin none --description "Keep a frame from the porch camera."
opal bus action add --id warn-visitor --type shell --mode exec --executable /usr/local/bin/opal --args '["say","generate","speech","--text","Hello there. You are on camera. Have a lovely day.","--persona","vox"]' --stdin none --description "Politely greet a visitor."
opal bus rule add --id porch-visitor-response --topic porch.detection --conditions '[{"path":"data.detections[0].class_name","operator":"eq","value":"person"}]' --actions '["snapshot-porch","warn-visitor"]'
```

#### 12. Driveway is full

*look + think + say.* Three or more cars in the driveway means company. Snapshot, count the detections, and hear the verdict.

```bash
opal look stream snapshot str-driveway --output drive.jpg
opal look predict image --engine-id yolo --model-id yolo11n --source drive.jpg | opal think task add --prompt "Using only these detections: if three or more cars appear, reply with one sentence announcing that the driveway is full; otherwise reply with exactly the word clear." | opal say generate speech -
```

#### 13. The camera went dark

*look + bus + say.* A stream fails; you hear about it before the burglars do.

```bash
opal look stream watch str-front | opal bus event publish --topic front.stream --source opal-look --data -
opal bus action add --id announce-camera-down --type shell --mode exec --executable /usr/local/bin/opal --args '["say","generate","speech","--text","A camera stream has failed. Please check the cameras."]' --stdin none --description "Announce a failed camera stream."
opal bus rule add --id camera-down --topic front.stream --conditions '[{"path":"data.status","operator":"eq","value":"failed"}]' --actions '["announce-camera-down"]'
```

#### 14. Off the couch, Biscuit

*look + bus + think + say.* The dog shows up on the couch camera. Think writes a fresh scolding every time, so Biscuit never gets used to it, and delivers it through the `speak` action.

```bash
opal look stream watch str-living-room | opal bus event publish --topic couch.detection --source opal-look --data -
opal bus action add --id scold-dog --type http --method POST --url http://127.0.0.1:8083/api/v1/task/ --body-mode template --body '{"prompt":"A dog named Biscuit just climbed onto the couch. Write one short, firm, funny sentence telling him to get off, then say it aloud with the speak action.","max_steps":4}' --description "Ask Think to scold the dog out loud."
opal bus rule add --id couch-patrol --topic couch.detection --conditions '[{"path":"data.detections[0].class_name","operator":"eq","value":"dog"}]' --actions '["scold-dog"]'
```

#### 15. The visitor digest

*look + bus + think + say.* Republished detections pile up in Bus all day; Think summarizes them at night. This reuses the `yard.detection` republisher from recipe 8.

```bash
opal bus event list --topic yard.detection --limit 100 | opal think task add --prompt "Summarize today's front-yard visitors in two sentences: roughly how many visits and at what times of day." | opal say generate speech -
```

#### 16. Say "cheese"

*listen + bus + look.* A spoken command snapshots the front camera stream. This needs a running stream, `str-front` here.

```bash
opal listen intent add --name camera.snapshot --description "Capture a frame from the front camera" --phrases '["take a picture","snapshot the front yard","say cheese"]'
opal bus action add --id capture-front --type shell --mode exec --executable /usr/local/bin/opal --args '["look","stream","snapshot","str-front","--output","/tmp/cheese.jpg"]' --stdin none --description "Snapshot the front camera stream to a file."
opal bus rule add --id voice-snapshot --topic opal.listen.intent.match --conditions '[{"path":"data.intent_name","operator":"eq","value":"camera.snapshot"}]' --actions '["capture-front"]'
```

#### 17. "Who's at the door?"

*listen + bus + think + look + say.* All five services, one question. Listen hears it, Bus hands it to Think, Think runs the camera check through a registered action, reads the execution result, and answers with `speak`.

```bash
opal look stream start --source rtsp://192.168.1.40:554/stream1 --engine-id yolo --model-id yolo11n
opal listen intent add --name door.who --description "Ask who is at the front door" --phrases '["who is at the door","is someone outside","check the front door"]'
opal bus action add --id look-front-door --type http --method POST --url http://127.0.0.1:8082/api/v1/predict --body-mode template --body '{"engine_id":"yolo","model_id":"yolo11n","source":"http://127.0.0.1:8082/api/v1/stream/str-front/snapshot"}' --description "Run detection on the current front-door frame and return the detections." --keywords '["camera","door","look"]'
opal bus action add --id answer-door --type http --method POST --url http://127.0.0.1:8083/api/v1/task/ --body-mode template --body '{"prompt":"Run the look-front-door action, then use the speak action to say in one sentence who or what is at the front door.","max_steps":6}' --description "Ask Think to check the door and answer aloud."
opal bus rule add --id who-is-there --topic opal.listen.intent.match --conditions '[{"path":"data.intent_name","operator":"eq","value":"door.who"}]' --actions '["answer-door"]'
```

### The classroom

#### 18. Random facts

*think + say.* One fact, spoken, on demand.

```bash
opal think task add --prompt "Tell me one surprising, true fact about octopuses in a single sentence." | opal say generate speech -
```

#### 19. "Tell me something interesting"

*listen + bus + think + say.* The same trick, hands-free.

```bash
opal listen intent add --name fact.random --description "Ask for a random fact" --phrases '["tell me something interesting","give me a fun fact","surprise me"]'
opal bus action add --id tell-fact --type http --method POST --url http://127.0.0.1:8083/api/v1/task/ --body-mode template --body '{"prompt":"Pick one surprising, true fact from science or history and say it aloud in a single sentence with the speak action.","max_steps":3}' --description "Ask Think to speak a random fact."
opal bus rule add --id fact-on-demand --topic opal.listen.intent.match --conditions '[{"path":"data.intent_name","operator":"eq","value":"fact.random"}]' --actions '["tell-fact"]'
```

#### 20. Make up a story about...

*think + say.* A bedtime story, streamed so the narration starts before the ending is synthesized.

```bash
opal think task add --prompt "Make up a two-minute bedtime story about a lighthouse keeper's cat who is afraid of the dark." --timeout-seconds 300 | opal say generate stream-speech - --persona vox --speed 0.9
```

#### 21. A story about whatever they just asked for

*listen + bus + think + say.* Say "tell me a story about dragons" and the transcript carries the subject into Think's prompt.

```bash
opal listen intent add --name story.tell --description "Ask for a made-up story" --phrases '["tell me a story about","make up a story about","story time"]'
opal bus action add --id tell-story --type http --method POST --url http://127.0.0.1:8083/api/v1/task/ --body-mode template --body '{"prompt":"A child asked for a story with these words: {{data.transcript}}. Make up a one-minute story on that subject and tell it aloud with the speak action.","timeout_seconds":300}' --description "Ask Think to tell a story about the requested topic."
opal bus rule add --id story-time --topic opal.listen.intent.match --conditions '[{"path":"data.intent_name","operator":"eq","value":"story.tell"}]' --actions '["tell-story"]'
```

#### 22. Multiplication tables

*think + say.* The seven times table, recited at a pace a nine-year-old can follow.

```bash
opal think task add --prompt "Recite the 7 times table from 7 times 1 through 7 times 12. One fact per sentence, with numbers written as words." | opal say generate speech - --speed 0.85
```

#### 23. Timed multiplication tables

*think + say + listen + bus.* A drill with a clock. Think asks each question through `speak`. The student answers into the live microphone, Listen publishes the match, and Bus forwards the transcript plus the whole event, timestamp included, into the same Think session. Think marks late answers and asks the next question.

```bash
opal think session add --title "Timed sevens"
opal listen intent add --name math.answer --description "A spoken answer to a math question" --phrases '["the answer is","my answer is","is it"]'
opal bus action add --id grade-answer --type http --method POST --url http://127.0.0.1:8083/api/v1/task/ --body-mode template --body '{"session_id":"ses-sevens","prompt":"The student answered: {{data.transcript}}. The context holds the answer event with its timestamp. If the answer is wrong, or arrived more than five seconds after your last question, count it as a miss. Use the speak action to give the verdict and ask the next question. After ten questions, speak the final score instead.","context":"{{event}}","max_steps":4}' --description "Grade a spoken answer in the timed drill session."
opal bus rule add --id timed-drill --topic opal.listen.intent.match --conditions '[{"path":"data.intent_name","operator":"eq","value":"math.answer"}]' --actions '["grade-answer"]'
opal listen recognition start
opal think task add --prompt "Start a timed drill of the 7 times table. Ask the first question aloud with the speak action and remember when you asked it." --session-id ses-sevens
```

#### 24. Verbal quiz

*think + say + listen.* Think asks, Say speaks, Listen transcribes the answer, and Think grades it. The session keeps score between turns.

```bash
opal think session add --title "Capitals quiz"
opal think task add --prompt "You are a quizmaster. Ask me question one about world capitals. Do not reveal the answer." --session-id ses-quiz | opal say generate speech -
opal listen recognition test-audio answer-1.wav | opal think task add --prompt "The context is a recognition result. Grade its transcript as my answer, tell me the score so far, and ask the next question." --session-id ses-quiz | opal say generate speech -
```

#### 25. Math questions

*think + say + listen.* A word problem, a spoken attempt, and feedback that explains instead of just judging.

```bash
opal think session add --title "Word problems"
opal think task add --prompt "Ask me one word problem about fractions suitable for a ten-year-old. Do not give the answer." --session-id ses-math | opal say generate speech -
opal listen recognition test-audio my-answer.wav | opal think task add --prompt "The context is a recognition result. Check its transcript against the problem you asked. If it is wrong, explain the first mistake in two sentences without giving the final answer." --session-id ses-math | opal say generate speech -
```

#### 26. Spelling bee

*think + say + listen.* Say pronounces the word slowly; the student spells it aloud; Think is the judge.

```bash
opal think session add --title "Spelling bee"
opal think task add --prompt "Pick one commonly misspelled English word for a twelve-year-old. Reply with the word only." --session-id ses-bee | opal say generate speech - --speed 0.8
opal listen recognition test-audio spelling-attempt.wav | opal think task add --prompt "The context is a recognition result whose transcript is my letter-by-letter spelling of your word. Tell me whether it is correct, then spell the word properly." --session-id ses-bee | opal say generate speech -
```

#### 27. Language practice

*think + say.* Translate a sentence and hear it in a native voice.

```bash
opal think task add --prompt "Translate into Spanish: Where is the library, and does it have snacks? Reply with the translation only." | opal say generate speech - --voice-id es-es-davefx-medium --speed 0.9
```

#### 28. Read my homework to me

*look + think + say.* Photograph the worksheet, detect what is on the page, and get a hint rather than the answer.

```bash
opal look predict image --engine-id yolo --model-id yolo11n --source worksheet.jpg | opal think task add --prompt "These detections are from a homework problem. Describe what is on the page in two short sentences, then offer to explain how to approach it." | opal say generate speech -
```

### Voice assistant

#### 29. Ask Opal anything

*listen + bus + think + say.* The classic. A catch-all intent forwards the transcript to Think, which answers out loud.

```bash
opal listen intent add --name assistant.ask --description "A general question for the assistant" --phrases '["i have a question","answer me this","can you tell me"]'
opal bus action add --id ask-think --type http --method POST --url http://127.0.0.1:8083/api/v1/task/ --body-mode template --body '{"prompt":"Answer the question in this transcript in at most two sentences, and say the answer aloud with the speak action. Transcript: {{data.transcript}}","max_steps":4}' --description "Ask Think to answer a spoken question aloud."
opal bus rule add --id ask-opal --topic opal.listen.intent.match --conditions '[{"path":"data.intent_name","operator":"eq","value":"assistant.ask"}]' --actions '["ask-think"]'
```

#### 30. Lights, with manners

*listen + bus + say.* One rule, two independent actions: the hub switches the lights and the house confirms. The `room` slot fills the URL path.

```bash
opal bus action add --id lights-on --type http --method POST --url 'http://127.0.0.1:8123/api/lights/{{data.slot_values.room}}/on' --body-mode none --description "Turn on the lights in the requested room."
opal bus action add --id confirm-lights --type shell --mode exec --executable /usr/local/bin/opal --args '["say","generate","speech","--text","Lights on in the {{data.slot_values.room}}."]' --stdin none --description "Confirm the lights aloud."
opal bus rule add --id lights-on-rule --topic opal.listen.intent.match --conditions '[{"path":"data.intent_name","operator":"eq","value":"lights.turn_on"},{"path":"data.slot_values.room","operator":"exists","value":true}]' --actions '["lights-on","confirm-lights"]'
```

#### 31. The dinner bell

*listen + bus + say.* Say "call everyone for dinner" and let a louder voice do the shouting.

```bash
opal listen intent add --name announce.dinner --description "Announce that dinner is ready" --phrases '["call everyone for dinner","dinner is ready","ring the dinner bell"]'
opal bus action add --id announce-dinner --type shell --mode exec --executable /usr/local/bin/opal --args '["say","generate","speech","--text","Dinner is ready. This is not a suggestion.","--volume","1.5"]' --stdin none --description "Announce dinner loudly."
opal bus rule add --id dinner-bell --topic opal.listen.intent.match --conditions '[{"path":"data.intent_name","operator":"eq","value":"announce.dinner"}]' --actions '["announce-dinner"]'
```

#### 32. Morning briefing

*think + bus + look + say.* One command. Think checks the porch through the `look-front-door` action from recipe 17 and reports through `speak`.

```bash
opal think task add --prompt "Give me a morning briefing. Run the look-front-door action to check the porch, then use the speak action to tell me in two sentences what is out there and wish me a good morning." --max-steps 6
```

#### 33. How is my hearing?

*listen + think + say.* A spoken verdict on the voice pipeline's latency.

```bash
opal listen performance summary --limit 50 | opal think task add --prompt "In one sentence, say whether this voice pipeline is fast or slow and which stage takes the longest." | opal say generate speech -
```

#### 34. Goodnight mode

*say + listen + look.* Three profile switches: a quiet voice, a short list of night-time intents, and a night-time detection setup.

```bash
opal say profile activate 2
opal listen profile activate 3
opal look profile activate 2
```

### Home automation

#### 35. The doorbell

*bus + say + look.* Any device that can publish an event becomes a doorbell that announces itself and takes a picture. It reuses `capture-front` from recipe 16.

```bash
opal bus action add --id announce-doorbell --type shell --mode exec --executable /usr/local/bin/opal --args '["say","generate","speech","--text","Someone is at the {{data.door}} door."]' --stdin none --description "Announce which doorbell was pressed."
opal bus rule add --id doorbell --topic home.doorbell.pressed --conditions '[]' --actions '["announce-doorbell","capture-front"]'
opal bus event publish --topic home.doorbell.pressed --data '{"door":"front"}'
```

#### 36. Welcome home

*look + bus + say.* A person appears on the hallway camera; the house says hello.

```bash
opal look stream watch str-hallway | opal bus event publish --topic hallway.detection --source opal-look --data -
opal bus action add --id welcome-home --type shell --mode exec --executable /usr/local/bin/opal --args '["say","generate","speech","--text","Welcome home. The dog has been told you were gone for years."]' --stdin none --description "Greet someone arriving home."
opal bus rule add --id greet-arrival --topic hallway.detection --conditions '[{"path":"data.detections[0].class_name","operator":"eq","value":"person"}]' --actions '["welcome-home"]'
```

#### 37. Thirsty tomatoes

*bus + think + say.* A moisture sensor publishes a reading. Below 20 percent, Think turns the number into a reminder and speaks it.

```bash
opal bus action add --id water-reminder --type http --method POST --url http://127.0.0.1:8083/api/v1/task/ --body-mode template --body '{"prompt":"A garden sensor reports low soil moisture. The reading is in the context. Use the speak action to give a one-sentence watering reminder that names the bed and the moisture percentage.","context":"{{event}}","max_steps":3}' --description "Ask Think to speak a watering reminder."
opal bus rule add --id thirsty-plants --topic 'garden.*' --conditions '[{"path":"data.moisture_pct","operator":"lt","value":20}]' --actions '["water-reminder"]'
opal bus event publish --topic garden.soil.moisture --source greenhouse-pi --data '{"bed":"tomatoes","moisture_pct":14.2}'
```

#### 38. Leak alarm

*bus + say + look.* A water sensor trips: announce it and grab a frame of the basement for the insurance claim. This needs a running `str-basement` stream.

```bash
opal bus action add --id announce-leak --type shell --mode exec --executable /usr/local/bin/opal --args '["say","generate","speech","--text","Water detected in the {{data.location}}. This is not the fun kind of indoor pool.","--volume","1.5"]' --stdin none --description "Announce a water leak."
opal bus action add --id snapshot-basement --type shell --mode exec --executable /usr/local/bin/opal --args '["look","stream","snapshot","str-basement","--output","/tmp/leak.jpg"]' --stdin none --description "Snapshot the basement camera to a file."
opal bus rule add --id leak-response --topic home.leak.detected --conditions '[]' --actions '["announce-leak","snapshot-basement"]'
```

#### 39. Workshop safety officer

*look + bus + say.* A person shows up on the workshop camera and gets reminded about their eyes.

```bash
opal look stream watch str-workshop | opal bus event publish --topic workshop.detection --source opal-look --data -
opal bus action add --id safety-reminder --type shell --mode exec --executable /usr/local/bin/opal --args '["say","generate","speech","--text","Safety glasses. You only get two eyes, and no, the warranty has expired."]' --stdin none --description "Remind the woodworker about safety glasses."
opal bus rule add --id saw-safety --topic workshop.detection --conditions '[{"path":"data.detections[0].class_name","operator":"eq","value":"person"}]' --actions '["safety-reminder"]'
```

### Office and computer

#### 40. The build finished

*bus + say.* Any script that can publish an event can talk. The `speak` action reads `data.text`.

```bash
opal bus rule add --id ci-announcer --topic 'ci.*' --conditions '[{"path":"data.text","operator":"exists","value":true}]' --actions '["speak"]'
opal bus event publish --topic ci.build.finished --source jenkins --data '{"text":"The build passed. You may now exhale."}'
```

#### 41. Log triage

*look + think + say.* Let Think read the log tail so you do not have to.

```bash
opal look service log --lines 50 | opal think task add --prompt "This is a service log tail. Name the most serious problem in one sentence, or say that it looks healthy." | opal say generate speech -
```

#### 42. Your laptop left without you

*look + think + say.* Check whether the laptop is still on the desk, and hear about it if it is not.

```bash
opal look stream snapshot str-desk --output desk.jpg
opal look predict image --engine-id yolo --model-id yolo11n --source desk.jpg | opal think task add --prompt "These detections are of a desk. If no laptop appears, reply with one sentence announcing the laptop has left the desk; otherwise reply with exactly the word still-here." | opal say generate speech -
```

#### 43. Stand-up digest

*bus + think + say.* Yesterday's events, in three sentences, before the meeting that should have been an email.

```bash
opal bus event list --from 2026-11-09T00:00:00Z --to 2026-11-10T00:00:00Z --limit 200 | opal think task add --prompt "Summarize these events in three short sentences for a team stand-up. Group them by topic." | opal say generate speech -
```

#### 44. Dock activity review

*look + bus + think.* Republish a loading-dock detection stream, then ask for the highlights.

```bash
opal look stream watch str-dock | opal bus event publish --topic dock.detection --source opal-look --data -
opal bus event list --topic dock.detection --limit 200 | opal think task add --prompt "Summarize this loading-dock activity in three sentences: what appeared, when, and anything unusual."
```

#### 45. Why didn't that work?

*bus + think + say.* Hand a failed execution record to Think for a diagnosis.

```bash
opal bus execution list --status failed --limit 5
opal bus execution show exe-41 | opal think task add --prompt "This is a failed action execution record. Explain the most likely cause in one sentence and suggest one fix." | opal say generate speech -
```

### Fleet operations

#### 46. Fleet roll call

*say + listen + look + think + bus.* Tail every service's log, then a spoken all-clear.

```bash
opal say service log --lines 1
opal listen service log --lines 1
opal look service log --lines 1
opal think service log --lines 1
opal bus service log --lines 1
opal say generate speech --text "All five services are alive and logging. Suspiciously alive."
```

#### 47. Back up everything

*say + listen + look + think + bus.* A managed recovery snapshot of every service's configuration, with a receipt you can hear.

```bash
opal say config save
opal listen config save
opal look config save
opal think config save
opal bus config save
opal say generate speech --text "All five configurations are snapshotted. You may now break things."
```

#### 48. Configuration audit

*bus + look + think.* Save two configurations to files and ask Think to find loose ends.

```bash
opal bus config save --output event-config.yaml
opal think task add --prompt "This is a bus service configuration export. List any rule that references an action ID that is not defined, or say there are none."
opal look config save --output look-config.yaml
opal think task add --prompt "This is a vision service configuration export. List any profile or setting that references an engine or model that is not defined, or say there are none."
```

#### 49. Rehearsal without hardware

*listen + bus + say.* Prove the whole chain without a microphone or a camera: Listen matches the text, Bus dry-runs the rule, and `speak` is fired by hand.

```bash
opal listen recognition test-text --text "call everyone for dinner"
opal bus rule test dinner-bell
opal bus action execute speak
```

#### 50. Lights out

*say + listen + look + think + bus.* A dignified sign-off, a marker in the event history, and five clean stops. Bus goes last so it can record the others leaving.

```bash
opal say generate speech --text "All OPAL services are standing down for maintenance. Goodnight."
opal bus event publish --topic ops.fleet.shutdown --source cli --data '{"reason":"scheduled maintenance"}'
opal look service stop
opal listen service stop
opal think service stop
opal say service stop
opal bus service stop
```
