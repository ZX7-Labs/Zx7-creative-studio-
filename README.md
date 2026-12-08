# ZX7 BODY

> Developer entry: [AGENTS](AGENTS.md) → [current STATE](project-brain/STATE.md) → [document map](docs/DOCUMENT_MAP.md). This README is installation and usage reference, not current project status.

An open-source creative execution system operated by AI. The goal is one
workspace for design, editing, animation, CGI, VFX and sound, with detailed
control over the creative project and its output.

The current implementation provides a tool catalog, editable project controls,
native Blender projects, media rendering, source custody and resumable jobs.
Available operations depend on the engines installed on the host. Development
is active; this is not a completed all-purpose creative suite.

**Where to start:** [Fixed build blueprint](docs/BUILD_BLUEPRINT.md) (what ZX7 MUST become), [documentation ownership map](docs/DOCUMENT_MAP.md) (which source governs each fact), [current engineering STATE](project-brain/STATE.md) and [typed execution ledger](project-brain/EXECUTION_LEDGER.json) (what is actually built, failed or open). [Independent product audit](project-brain/EVIDENCE/2026-11-28-INDEPENDENT-PRODUCT-AUDIT.md) records the evidence and completion strategy. [Forensic failure register](project-brain/EVIDENCE/FAILURE_REGISTER.md) preserves original model-run blockers and exact logs. No A–L professional field is certified solely by these docs.

The current [architecture](docs/architecture.md),
[reuse research](docs/reuse-research.md) and
[video research plan](docs/video-research-plan.md) record foundation decisions,
their evidence and remaining acceptance gates.

## Source-attested 5.1 sound production (BODY compositor)

`body.composite_mix` accepts an **optional** `canvas.audio_bus`, for
example `{"sample_rate":48000,"channel_layout":"5.1"}` (96000 Hz
also physically tested). A six-channel source must physically report named `5.1` speakers and keeps
the original channels unchanged. Mono dialogue or stereo music can also join
the same 5.1 mix through an **explicit, one-to-one source-channel map**:
`"speaker_map":{"FC":0}` assigns actual mono channel 0 to Center;
`"speaker_map":{"FL":0,"FR":1}` assigns stereo source channels 0/1 to
Front Left/Right. All nonassigned output speakers stay silent on that track.
Missing/duplicate/unrecognized source channels, untrusted speaker names and
implicit 5.1→stereo downmix refuse before rendering; the old stereo route
retains its original behavior.

For a targeted non-destructive edit, a 5.1 audio track can additionally declare
`"speaker_gains_db":{"FR":-12}`. BODY validates numeric gains and preserves
other speaker channels; it does not execute arbitrary model-written filters.
Each revision has a separate editable project plan and physically encoded
A/V master. [The physical test](.github/workflows/zx7-audio-clock-physical.yml)
retains six-channel original/revised films, a separately source-attested
original 5.1 ambience + mono dialogue + stereo music soundtrack and its
host-owned BODY-tool output, editable plans, original PCM sources, speaker
RMS, EBU R128/true-peak observations, and 108 exact audio-clock cases. The broadcast analyzer imposes no default LUFS target.

**Scope:** This is the existing source/rights-protected BODY compositing
route; it does **not** establish 5.1 editing parity in Velorn's GUI,
semantic music/dialogue listening, a creative model, or professional
mastering/quality acceptance.

## Native video editor

The complete [Velorn editor](third_party/velorn) is pinned at
`b3c02adbd5c0779feb8abf34978299e9502cc0e7`. Its native project, UI,
compositor, mixer and exporter are reused. Run `git submodule update --init
--recursive` to obtain source; [setup and native export test](engines/velorn/README.md)
explain how to run it locally without a hosted AI API.

The [execution record](research/editor-integration-evidence.json) verifies a
scripted native edit, saved revisions, application restart/reopen and actual
audiovisual export; it is not an autonomous AI or artistic-quality evaluation.

Python `LocalEditorClient` preserves native MCP schemas and requires explicit
host grants. `body_catalog(workspace, editor_client=client)` attaches granted
operations to the existing BODY catalog. Professional field completion,
autonomous creative acceptance and complete desktop distribution remain open.

For an MCP-capable local AI client, the [standard MCP launcher](engines/velorn/README.md#connect-a-local-ai-client-through-standard-mcp)
starts the existing editor and the permissioned bridge in one process. Install
the optional `.[editor]` extra; host configuration controls grants and media
roots. Models remain separate and no hosted AI API is required.
The [SDK-client execution record](research/editor-mcp-evidence.json) preserves
the measured scope and exact tested source digests.

## Install Studio from source on Ubuntu

From this checkout on Ubuntu 24.04 x86-64, run the source installer as your
normal user. It uses `sudo` for Ubuntu packages and the Chromium sandbox
helper. The installed Studio, editor, and bundled Node run under your account.

```sh
bash scripts/install-zx7-linux.sh
export PATH="$HOME/.local/opt/zx7-studio/bin:$PATH"
zx7-studio init ./my-studio
zx7-studio doctor ./my-studio
```

Start your local OpenAI-compatible model server before `init` or choose the
hosted NVIDIA route explicitly. An alternative install prefix can be passed as
the installer argument. An existing prefix is refused. The install builds
the pinned editor and downloads its public build dependencies.

## Attach an external local Brain through one standard MCP connection

For the **cumulative source-pinned** editor, install a fresh prefix and
initialize a private workspace without any inference endpoint or model ID:

```sh
bash scripts/install-zx7-linux.sh --loss-aware-range "$HOME/.local/opt/zx7-combined"
export PATH="$HOME/.local/opt/zx7-combined/bin:$PATH"
zx7-studio init ./my-studio --provider external
zx7-studio doctor ./my-studio --installed-body-tools
zx7-studio-mcp --workspace ./my-studio
```

The stdio attachment reads the workspace's canonical editor source, private
grants and state directory by default; explicit `--source`, `--config` and
`--state` remain available to trusted host callers. External mode does not
run Studio's internal inference command.

Configure the executable and arguments in the local client's MCP settings.
The command starts the existing native editor and exposes one live, host-granted
catalog of native and installed BODY tools through the existing gateway.
The host config is the shared read/write ceiling; the state directory must
already exist privately. The model cannot grant more tools. The workspace
lock prevents a second Studio session; native revision fences, source custody,
call budgets and readback remain in force. It does not itself run a model,
upload media or certify creative results. Use only an owner-trusted local
client/model; the stdio server cannot determine where an external client sends
its observations. No network research is implicitly admitted.

## Text-only creative Brain + BODY-owned local learned perception (opt-in)

A native creative Brain may remain an ordinary **text-only** model; it does not
need to accept image, audio or video content types. Physical pixels, sample
clocks and source custody already live inside BODY. To add learned object,
scene, motion, voice or music *hypotheses*, an owner may **separately** start
an installed, rights-compatible local sensory model with an OpenAI-compatible
`/v1/models` and `/v1/chat/completions` endpoint that accepts original
`image_url`, `audio_url` and `video_url` media data. This is a BODY
peripheral, **not** the creative Brain. No hosted provider, new project store,
model weights or API keys are installed or used automatically.

Start both local servers yourself, keep the sensory processor bound to a
literal loopback address, and run the real installed native owner workflow.
The following model ID is an **example**: replace it with the exact ID actually
reported by your local processor at `GET /v1/models`:

```sh
zx7-studio run ./my-studio \
  --brief-file ./brief.txt \
  --enable-installed-body-tools \
  --body-perception-base-url http://127.0.0.1:8000 \
  --body-perception-model-id tencent/WeMM-Video-2B
```

The installed Brain remains whichever **text-only** model the workspace
selected through its own local adapter. BODY checks the separate perception
model inventory before opening the editor, rechecks original MediaVault rights
and byte SHA for each current model decision, and automatically attaches
bounded source-bound learned-language observations. For native rendered-frame
and original WAV review, BODY converts independently verified media bytes to
textual observations and calls the Brain's usual `decide(context)`, rather
than requiring `decide_with_images`, `decide_with_audio` or `decide_with_av`.
If the local perception engine fails, the response labels the missing learned
observation; numeric/pixel evidence remains distinct and no invented meaning
is supplied. Native CAS, source custody and editor write grants are unchanged.

One suitable **candidate** is Tencent's WeMM-Video family (2B/4B/9B/35B-A3B)
served locally through its documented vLLM/SGLang OpenAI-compatible protocol;
see [upstream source and serving instructions](https://github.com/Tencent/WeMM-Video).
It is **not** bundled, required or independently production-qualified by ZX7.
Check each exact model checkpoint's license, upstream source and GPU/RAM demands
before installing it. Original full video/audio understanding, semantic
accuracy, localization, crossmodal memory, real-model art-directed revision and
independent professional A–L acceptance remain **unproven**. A BODY textual
hypothesis is not ground truth, evidence of a verified export or artistic
approval. For local owners who do not install any learned engine, the existing
automatic physical visual/audio signals remain available; they are not
falsely called deep semantic understanding.

## Create and revise a native project

On Linux, install Python 3.11+, Node, FFmpeg/FFprobe and the pinned editor's
[build dependencies](engines/velorn/README.md). Run Electron as an ordinary user
with its Chromium sandbox enabled. Start a local OpenAI-compatible model server
separately. Studio selects it automatically if `/v1/models` lists one
model. If the server lists several, pass `--model-id` to choose one.

```sh
python -m pip install '.[editor,production]'
zx7-studio init ./my-studio --source ./third_party/velorn
zx7-studio doctor ./my-studio
zx7-studio doctor ./my-studio --installed-body-tools
zx7-studio run ./my-studio --brief-file ./brief.txt --asset ./source.mov --rights 'I own this footage'
zx7-studio status ./my-studio
```

The `--source` override is optional when a built editor is already present at
`share/zx7-studio/velorn` under the active Python installation or in the
matching source checkout.

The optional `doctor --installed-body-tools` shows **actual installed local BODY
operations** from the same source catalog used during a Studio run. It performs
no tool call, creates no vault/SQLite file, and does not grant cloud media access.
This is a technical installation inventory, **not** professional CGI/VFX, audio,
design or full A–L creative acceptance.

For an **opt-in local-only** combined creative-tool session (same Brain, same
host gateway and budget), enable the actual installed BODY catalog:

```sh
zx7-studio run ./my-studio --brief-file ./brief.txt --enable-installed-body-tools
```

This exposes real installed/host-granted visual-graph, motion, Blender/CGI/VFX,
color, audio, MLT/OTIO and other BODY tools alongside the native editor; missing
runtime dependencies are **not** advertised as working tools. It does not
install Blender, licensed fonts, voices, OpenEXR or model weights, and it does not
turn produced renders into automatically editable Velorn clips. The original
BODY keeps workspace-scoped input validation, rights/source custody and output
publication. Network-only BODY research tools are not granted by this flag.
NVIDIA or other hosted-model use is rejected in this combined mode until a
distinct privacy/egress review. Full creative integration, real model judgment,
cross-engine interchange and professional artistic quality remain open gates.

`doctor` checks installed runtime files, the source pin, editor build and actual
local model inventory before inference. Sessions discover the granted native
capabilities in bounded groups to fit the current tool request. It reports
missing setup; it does not
install an engine or download model weights. A graphical display is required;
for headless runs supply `--xvfb-binary /path/to/Xvfb` if available.

Revise an existing saved native project using the same command with
`--project ./my-studio/projects/PROJECT_DIRECTORY` and a new brief. Before opening
the project for editing, the host keeps a private copy of its exact saved native
document in the run's session directory. The status records the checkpoint path,
byte count and SHA-256. The copy references the existing project media and stays
available after an interrupted revision. The host opens and verifies the selected
project before the model chooses editing actions. Each run preserves
private source copies, rights declarations, a native journal and status under
its workspace. A completed run means the model finished with verified export
evidence; artistic approval remains separate. An interrupted or failed run is
retained for inspection and is never automatically replayed.

### Inspect creative revisions and human–AI collisions

The native project is the authority. Saved .comfystudio documents can be
compared **read-only**, without a model, cloud request, source conversion or
editing another person's work:

    zx7-studio compare-native ./project/revision-1.comfystudio ./project/revision-2.comfystudio
    zx7-studio review-native ./project/base.comfystudio ./project/human.comfystudio ./project/ai-candidate.comfystudio

These commands read two or three existing owner-controlled native project files
(or project directories containing project.comfystudio). They return
machine-readable SHA-256 provenance, actual native object IDs, changed field
**paths** and hashes, clip/track/asset/keyframe/marker/order differences,
source/render recheck requirements, and conservative overlapping-edit flags.
Raw titles, paths, owner media, voice, text values and model prompts are not
included in the result. Unknown native properties still affect the exact
fingerprints; nothing is silently flattened to an invented universal JSON
editing format. Redirected files, duplicate IDs/keys, orphaned clip references
and oversized or changing input are refused.

The three-way view compares a shared native base against separate human and
AI *candidate* saves. A result of no_known_overlap is **not** a safe
auto-merge or write permit: the native editor's live revision CAS, original
source checks, explicit grants and actual saved/rendered observation remain
mandatory. These operations neither merge documents nor certify human
intervention, genuine model artistry, audio semantics, legal rights or
professional visual quality. They are a bounded source-aware instrument toward
G1 collaboration and the later experimental G2 Creative State Fabric
comparison, **not a claim that the entire medium or A–L product is done**.

In **fresh** `zx7-studio run --reviewed-av-revision` sessions, the existing native
model gateway can also expose three separately host-granted **READ** operations:
`zx7_list_saved_render_revisions`, `zx7_compare_saved_render_revisions` and
`zx7_review_saved_render_candidates`. Their subjects are *only* saved native
snapshots registered by the host after original native save and render receipt
checks. A replaceable model may independently choose a source-attested
comparison using opaque export digests; model text cannot select an arbitrary
file, create a registration, merge documents or bypass native write guards.
Large diffs are paged with explicit incomplete-page indicators, and full
physical/creative verification remains a distinct gate. Existing-project runs
without fresh captured render-bound snapshots do not silently gain this
capability. No model success or professional artwork is implied by scripted
tool tests.

Use `run --reviewed-revision` to require two separately verified native renders
of the same timeline, with a model-observed frame on each side of an
acknowledged content edit. The second render must follow the latest edit and
its verified bytes must differ. The NVIDIA route also requires explicit
`--allow-cloud-image-upload` for this profile. Production quality assessment
still requires reviewing the actual picture, motion and sound.

For an **owner-operated picture-and-sound revision** rather than a
picture-only proof, use the existing Studio entry point:

```sh
zx7-studio run ./my-studio --brief-file ./brief.txt \
  --asset ./source.mov --rights 'I own or am licensed to use this media' \
  --reviewed-av-revision
zx7-studio status ./my-studio
zx7-studio verify ./my-studio SESSION_ID --max-decode-seconds 900
```

The model chooses native edits; the host requires actual A/V verification,
separated timed frames and decoded sound diagnostics before an independently
chosen revision and a second conforming export. A fresh/empty native projects
root allows the host to also retain exact saved native render snapshots. For
an already saved project, use `--project`; the host keeps a prior-state
checkpoint and does **not** pretend the project is a fresh trial.

`verify` is **read-only**: it re-hashes and fully decodes both previously
reviewed physical exports, rejects missing/silent/altered files and unmatched
source sessions, checks the corresponding populated editable native project,
and rechecks staged original hashes. For fresh projects it also binds the
final saved editable native document to both host-captured render snapshots,
rejecting an unchanged or substituted native revision. For existing projects
without render snapshots it explicitly reports that final source/render
correspondence has **not** been independently established.
It reports workspace-relative paths;
it does not upload media, publish to the internet, modify your source or
auto-retry uncertain writes. Rights remain owner-stated, not independently
licensed by this check. Native source presence is not proof that original
pixels or sound contributed to a final output; neither model independence nor
artistic/professional quality is certified by this technical command.

For an explicitly authorized **NVIDIA audiovisual review**, `run` additionally
requires **both** `--allow-cloud-image-upload` and
`--allow-cloud-audio-diagnostics`. The default sound-diagnostic route sends
only bounded text/numerical measurements; it **does not send raw WAV**.
The model may also choose `zx7_observe_verified_export_av_window` to inspect
2–4 actual verified frames and timed numerical sound measurements for a
specific creative interval. That combined sensor requires **both** existing
hosted visual and numeric-audio consents.

For the specifically configured
`nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` typed-tool Brain only,
`--allow-cloud-original-wav-upload` adds **separate explicit consent**
to transmit a short, source-SHA-bound original 16 kHz WAV excerpt (at most
3 seconds and 128 KiB). Other models are rejected, and hosted WAV egress
is off by default. This is an optional provider-specific audio-capable
transport, **not** evidence that the model understood dialogue, music,
emotion or mastering. No file audio is sent merely because numeric
diagnostics were allowed; the selected native observation remains host
permissioned. These flags do not waive **separate approval for paid model
execution, private media disclosure or publication**. The free local
model route has neither cloud-upload switch.

### Genuine NVIDIA audiovisual evaluation: no automatic paid inference

The original 2026-11-10 **visual-only** NVIDIA request was consumed and its
model-generated outputs **failed** the required delivery profile. It is **not**
permission to repeat a charge or to observe sound. The new source-backed
picture+sound model audition has a separate strict permission boundary:

- Repository [A/V evaluation request](research/nvidia-native-audiovisual-request.json)
  ships with `run_authorized: false`. A maintainer must deliberately review a
  **new synthetic-only** model grant and unique `request_id` in a separate
  committed change. Do **not** set approval to true for routine tests.
- Only an explicit **manual** GitHub Actions dispatch on `main` with mode
  `audiovisual` and that exact new `approval_request_id` can reach the
  provider step. Pull requests run **only offline denial and request tests**;
  ordinary pushes can never trigger paid inference. A missing NVIDIA secret
  is an error, never a local-model fallback.
- The hosted model may see bounded synthetic frames and **numerical audio
  diagnostic text**, never raw source WAV. Physical soundtrack decoding,
  source role/hash custody, actual editable project and two distinct reviewed
  A/V exports are checked by the trial runner and recorded on failure.
  Artifacts are limited to synthetic original media and redacted receipts,
  not the full Electron browser profile.
- **Important:** the reviewed request is an auditable admission record,
  not a cryptographically signed or guaranteed one-use token. Repository
  Actions permissions and a new explicit review before **each** charge still
  matter. No currently approved A/V run, tested neural artistry or monetary
  cost measurement is claimed by the inactive request.

`status` also checks the owning runner's live kernel locks. A saved `running`
record whose runner has died is annotated as needing attention without rewriting
that record or claiming recovery of an editor/render process.
For a running session with a private native journal, `native_progress` reports
acknowledged editor writes, recorded export verifications, and the latest
journal event, including a submitted native tool still awaiting a recorded
result. It reads complete records only and leaves the journal intact. Export
counts summarize earlier verifications rather than inspecting current media.

For the supported hosted NVIDIA adapter, choose `--provider nvidia` at `init`
and provide `NVIDIA_API_KEY` only to the trusted runner environment. Studio
uses the adapter’s default model unless you supply `--model-id`. Both
providers use the same native session and host grants. Uploading observation
images to NVIDIA additionally requires `--allow-cloud-image-upload` on `run`;
source text and tool results are part of the hosted model conversation.

Add `--allow-public-research` to `zx7-studio run` when the project can send
model-written public queries to external research services. Either model
transport can choose image, footage, sound or scholarly lookups, or search
public Wikipedia editions in the model's chosen source language. Studio reads
Wikimedia's public site registry once per research session. The built-in sources
require no separate search service or API key. For broader web coverage,
an owner can supply a local SearXNG instance with JSON output enabled via
`--searxng-url http://127.0.0.1:8082`. Studio keeps
these tools off by default and gives an enabled run eight research calls.
The model can repeat details from its brief in a query. Enable this flag only
when those details can be disclosed to the configured research services.
Search results are untrusted leads. Import or reuse of media requires separate
rights and source checks. See the [SearXNG search API](https://docs.searxng.org/dev/search_api.html).

The wheel contains MIT-licensed BODY code and a GPL-3.0-only native runtime.
It ships both license texts and upstream notices; its distribution metadata
records both licenses. The root MIT license does not replace the native
runtime's GPL terms. See the [native source and notices](engines/velorn/README.md).

The installed package includes the MCP bridge; the complete pinned editor,
its Node dependencies and model runtime are installed separately. The existing
BODY service and specialized engine tools remain available below.

## Run locally

Python 3.11+ is required. The service is tested on Linux. Install FFmpeg/FFprobe
for media operations, Blender 4.5+ for native motion projects, and Inkscape for
SVG rasterization. These applications are installed separately.

```sh
python -m pip install '.[production]'
zx7-tools --workspace ./workspace
export ZX7_BODY_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
zx7-body --workspace-root ./workspace
```

Keep the same token in a second terminal to inspect the running service:

```sh
zx7-client tools
zx7-client describe body.motion_project
```

The authenticated service listens on `127.0.0.1:8765`. Discover tools and their
document schemas before submitting a project. Native operations run on the host;
missing engines are reported as requiring setup. Optional EXR and tracking
dependencies are available through `.[vfx_exr,vfx_tracking]`.

After a verified archive is restored with relocation enabled, use
`zx7-relink-mlt --workspace NEW --old-workspace OLD --source NEW/edit.mlt --out NEW/relinked.mlt`
to create a separately verified native project at the new media locations.
The old edit and prior execution history remain preserved; renders run again.

## Project and checks

- [AGENTS.md](AGENTS.md): product intent and development direction.
- [CAPABILITIES.md](CAPABILITIES.md): full original A–L capability scope, engineering invariants and release gates.
- [ENGINEERING_STANDARD.md](ENGINEERING_STANDARD.md): independent engineering judgment, research and verification; show original work when transitioning from a capability considered complete.
- `studio_next/`: execution, project controls, service, clients and tests.
- `motion_studio/`: existing 2D compositor and sample projects.
- `creative_director/`, `director_research/`, `voice_lab/`: optional research tools.
- `.github/workflows/`: automated verification and optional manual experiments.

GitHub Actions runs native rendering, source checks, security, browser, custody
and interchange tests. Run focused tests with `python -m unittest`; native tests
require their corresponding host engines and Python dependencies.

## Licenses

Repository code is covered by [LICENSE](LICENSE), except files with their own
notices. Velorn and the integration launcher are GPL-3.0-only; root terms do
not relicense them. External applications, model
weights, fonts, voices and media have their own terms. Research scripts do not
grant commercial rights to their models; the F5/XTTS comparison uses models with
non-commercial restrictions. Review the selected engine and asset licenses for
your deployment.
