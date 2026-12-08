# ZX7 — first-principles sensory cognition and model-native embodiment

**Research/design decision record · 8 December 2026 · founder-selected architecture B.**
**Status: original scientific-source review + source-specific architecture, NOT a built
sensory brain, empirical win, trained adapter, authorized inference, release, or
professional A–L acceptance.** Founder intent belongs in
[BRIEF](../BRIEF.md); binding product acceptance belongs in
[CAPABILITIES](../../CAPABILITIES.md). This record explains *why and how*.
The existing [13 November research](2026-11-13-AI-NATIVE-PERCEPTION-RESEARCH.md)
remains historically valid as a discriminating active-vs-passive observation
proposal, but its **model-must-request-next-probe** mechanism is NOT the
founder's chosen primary perceptual contract.

## Founder correction: NO Brain weights/API modifications; BODY is the engineered translator

**8 Dec owner refinement:** The powerful existing Brain is fixed. Do not
patch/fine-tune/retrain its weights, tokenizer, inner soft-token embedding
interfaces or choose a vision-capable replacement as the implementation.
All perception work is **inside BODY**, including model-independent
source-transduction, learned sensor recognizers, neural acoustic/visual
perception, temporal/state binding, current world knowledge, controlled
memory/dynamics and model-legible semantic encoding through the model's
*existing* supported external input API. A BODY-side learned interpreter
is permitted in principle, but needs real licensed weights/data, processor
version, hardware, source-bounded validation and actual measured outputs.

The prior research architecture described optional open-weight direct
embedding projection to illustrate what scientific systems sometimes do;
that is **not the current founder-authorized route** and must not be
silently introduced in the release. BLIP-2 demonstrates frozen-LLM bridges
require actual learned training, but its soft-token projection mechanism
is not directly available as a general black-box text-only API.
Instead the practical text-only path must output **rich grounded semantics
at the Brain's native language/structured interface**. Fidelity and
semantic grounding must be *proven*, not advertised as universal.

The Brain already has extensive conceptual and reasoning abilities, but
those abilities do not identify a voice, count visual objects, infer a
hidden motion or hear a song from arbitrary unlabeled PCM numbers. BODY
must discover/learn those facts from real data and express them clearly
enough that the frozen Brain can use them. Its model-specific parsing,
reasoning and representational limits remain measurable. If the selected
text-only Brain cannot distinguish two BODY-represented worlds with
materially different outcomes, the representation or external model
interface is insufficient, **not evidence that the worlds are identical**.

## Founder correction: every source detail must remain available; BODY does not decide artistic relevance

**Latest B instruction (8 December):** The faithful digital eye/ear does
NOT decide what to show because it is beautiful, ugly, important,
unimportant, worth editing or suitable for a story. Those are the capable
frozen Brain's decisions. BODY senses/encodes/source-aligns, may *recognize*
measurable entities/events with independent evidence, and transports a
model-comprehensible representation, but cannot silently drop visual
defects, dark details, negative evidence, minor colors, acoustic sources,
small movements, counterexamples or research facts to simplify creative
planning. Do not confuse sensory recognition with editorial attention.

**Biological corrective:** Photoreceptor signals undergo contrast and
other circuit processing before retinal ganglion spikes reach the brain;
the eye does *not* send every incident photon uncompressed. The cochlea
decomposes pressure waveform by frequency and encodes timing and intensity.
This teaches us to design physically faithful digital transduction, not
to place taste/importance policy inside the sensor. Primary sources:
[NCBI retinal ganglion processing](https://www.ncbi.nlm.nih.gov/books/NBK10789/)
and [NCBI auditory synopsis](https://www.ncbi.nlm.nih.gov/books/NBK10894/).

**Information theory and the frozen text-only interface:**
- Host-owned originals (losslessly byte-attested) are the full authorized
  evidence, NOT the same thing as their derived feature representation.
- Derived sensors retain exact spans, transformations, precision, status,
  measured features and source back-references. No editorial drops.
- Context-bound automatic ingress cannot carry an arbitrarily long film's
  raw frames and PCM samples at once. "Store everything" and "the fixed
  Brain understood everything" are different claims.
- BODY may transmit bounded segments and source-grounded structured
  coding across successive inference windows; the Brain owns any
  relevance-driven focus decisions, host enforces only privacy/rights,
  memory/time limits and physically necessary bandwidth constraints.
- If the actual language/API boundary cannot express a crucial distinction
  even with bounded continuation, admit the mismatch; no fabricated
  perfect sensory claim or cheap caption workaround.
- Scientific success requires the unchanged Brain to *demonstrably
  distinguish* unusual tiny visual/acoustic and research-detail
  counterexamples on first natural perception and permitted continuation,
  not only hear BODY narrate their presence.

This is a correction to any earlier B prose permitting BODY-driven
"relevant detail" selection, semantic reduction or aesthetic weighting.
Source sensors can form multiple channels, as real retinas do; preserving
the source and exposing coverage is mandatory. No new hidden direct model
vision/audio API, no model retraining and no separate helper Brain.

## 1. The precise problem (what is NOT being requested)

The owner chooses **B, not A**. Not a roster in which a text Brain asks a
separate image/audio chatbot what it sees, not new prompt packs, not a
"read_picture" capability that must be called before the Brain has any senses,
not a summary/caption/transcript masquerading as lived audiovisual
understanding, and not a model that needs to imitate human eyes/ears/emotions.

**Required experience:** attach an authorized, replaceable AI Brain to an
actual ZX7 project, research source, picture, soundscape, native 2D/3D scene
or creative environment. Without the Brain having to ask "what am I seeing or
hearing?", the BODY's **resident perception and learning machinery** must
automatically construct and refresh meaningful, grounded digital perceptual
state. The Brain receives an automatically integrated, *model-comprehensible*
account of the current world, learns/uses temporal relationships and memory,
imagines possible consequences, chooses creative action, and can distinguish
anticipated from physically observed results. This generalizes beyond audio/
video to documents, diagrams, scientific sources, motion, spatial scenes,
human expression and cross-domain creation. No mandatory media format, model
company or art style. Model replaceability and authenticated native control
remain non-negotiable.

"Perfect" means **the target is the complete cognitive function** rather than
mistaking a toy preview for a finished sensory system. No finite encoder,
human perception or model can guarantee correct knowledge of every hidden
aspect of every input. Measure coverage and errors; never certify perfection
without end-to-end evidence.

## 2. First-principles decomposition — what the biology actually teaches

Human sight is NOT a camera-to-brain description service:
photons -> rods/cones (phototransduction) -> retinal local circuits
(compression/contrast/ON-OFF, parallel pathways) -> optic/geniculate cortical
processing -> learned higher-order object, space, motion and context
representations. Human hearing is NOT dBFS-to-brain:
pressure/time variations -> mechanical cochlear filtering and hair-cell
transduction -> tonotopic and timing codes -> parallel brainstem/cortex
processing -> learned speech, voice, acoustic scene and meaning.
Brain regions also integrate spatial/temporal cross-sensory evidence;
attention, prior learning, memory and recurrent processing affect perceptual
interpretation. The hippocampus/visual cortex participate in predicting and
replaying prior experience. **These are interacting learned computations,
not evidence of a single reversible chemical "format" containing meaning.**

Therefore separate at least SIX *causal functions*, without copying neurons:

1. **Transduction/measurement:** faithful decoding and precise transformation
   of source energy/bits into useful multi-resolution signals. This is what
   deterministic algorithms can verify exhaustively.
2. **Feature formation:** spatial, temporal, spectral and structural patterns
   in source, possibly with trained encoders; preserve sufficient detail for
   later tasks and reversible drilldown. Do not compress away all fast events.
3. **Learned grounded semantics:** identity, scene, speech, events, sources,
   physical relations and their invariances learned through paired data,
   self-supervision and interaction; competing interpretations are retained.
4. **Multisensory binding:** common physical time and coordinates, cross-
   source relationships, native object provenance, contradictions and what
   is *not* observed.
5. **Persistent predictive state:** working context, episodic source-linked
   memory, slowly learned transferable concepts, dynamical state and
   prediction error (observation versus expectation).
6. **Imagination, action and correction:** simulate counterfactual edit
   consequences, select a native reversible act, render and compare its
   *actual* physical/sensory effect. Prediction is not a substitute for
   truth; neither subjective emotion nor audience preference is measured
   merely because a network predicts it.

A person does not explicitly execute a "what does my retina see?" tool on
every thought. ZX7's host should likewise continuously or
revision-triggeredly **sense and update before model inference**.
Selective deeper attention can be automatic, and explicit fine-grained
inspection remains an OPTIONAL instrument, not a prerequisite to the
existence of sight/sound.

**Important model correction:** a text-only LLM does not "understand only
zeroes and ones"; it receives learned token embeddings and has language-
trained latent knowledge. An arbitrary vector from a video encoder is not
automatically meaningful to that LLM. Mapping external sensory codes into
a model's useful representation requires **compatible prior learning,
an explicitly trained adapter/projection, or a semantically faithful
language/structured representation that the existing model can process**.
The latter can lose nuance and must be measured. Without weights access,
a hosted text-only API cannot be retrofitted with arbitrary internal soft
sensory tokens by the BODY. This is a real interface constraint, not a
reason to abandon the B architecture.

### Primary-source evidence and limits

- [NCBI, retinal pathways](https://www.ncbi.nlm.nih.gov/books/NBK10909/)
  and [parallel retinal streams](https://www.ncbi.nlm.nih.gov/books/NBK10922/):
  pre-cortical processing and multiple visual channels, not a single image
  caption to an all-purpose cortex.
- [US NIDCD, how hearing works](https://www.nidcd.nih.gov/health/how-do-we-hear)
  and [NCBI auditory synopsis](https://www.ncbi.nlm.nih.gov/books/NBK10894/):
  transduction, time/frequency filtering and ascending processing.
- [Original human STS audiovisual speech recordings](https://pmc.ncbi.nlm.nih.gov/articles/PMC12528836/):
  cross-sensory fusion involves temporal coordination; these experiments
  do NOT prescribe a literal artificial neural anatomy.
- [Original visual memory/prediction experiment](https://www.nature.com/articles/nn.4284),
  [2026 original human rapid visual learning](https://www.nature.com/articles/s41593-026-02496-6):
  past learning/recurrent processes can shape subsequent recognition.
- [2024 empirical review of predictive coding](https://pubmed.ncbi.nlm.nih.gov/38030100/):
  broad predictive-processing interpretations are not a complete empirically
  proven blueprint of every function of the human brain. Treat them as testable
  computational inspiration.
- [BLIP-2, original paper](https://proceedings.mlr.press/v202/li23q.html):
  *trained* bridging of frozen visual encoders and language models; frozen
  LLM does not spontaneously interpret arbitrary sensory embeddings.
- [Perceiver IO original paper](https://arxiv.org/abs/2107.14795):
  latent multimodal read/process/write is one technical approach, not a
  demonstrated universal lossless "perception language".
- [DreamerV3 original Nature paper](https://www.nature.com/articles/s41586-025-08744-2):
  world model + imagined trajectories trained from environmental experience;
  control-task achievement is not proof of art, emotion or professional film.
- [V-JEPA 2 primary research](https://ai.meta.com/research/publications/v-jepa-2-self-supervised-video-models-enable-understanding-prediction-and-planning/):
  representation/dynamics learning is promising; its task/workload is not
  a verified A–L creative studio.
- [Original cross-cultural music/emotion study](https://pmc.ncbi.nlm.nih.gov/articles/PMC6995018/):
  music can evoke consistent *patterns* of reported experiences, but affect
  varies with listeners/context; it is not a unique PCM property.

Use each study for a demonstrated mechanism only; never assume a press claim
implies the missing Brain-compatibility or creative-quality evidence.

## 3. Architecture alternatives and decisive choice

| Architecture | What it offers | Decisive defect / disposition |
| --- | --- | --- |
| Existing tools + Brain-initiated image/audio reads | Existing source-verified local probes and manual precision | The Brain starts without natural sensory state; query/turn/context overhead, inaccessible detail unless guessed; **KEEP as optional instrument only**. |
| One vector/caption/transcript "universal media language" | Low integration cost and some language/semantic utility | Not lossless, may omit decisive fast event, timing, mixed acoustic semantics, color/3D/source; opaque vector isn't legible to arbitrary untrained text-only LLM. **REJECT as system ground truth or sole ingress**. |
| Helpers/chain of picture and sound chatbots reporting to main Brain (A) | Reusable specialists | Model hierarchy, report lossy bottleneck and extra dialogue; **NOT the chosen primary architecture**. Specialists can be trained *internal perception components* without a second creative Brain. |
| **Resident BODY-native sensory/dynamics state + learned representations + automatic model-specific ingress (B)** | Natural attachment; physical ground truth; high-resolution internal state; replaceable brains; reversible native edits | Complex learned alignment, memory, compute budgets and calibration; must establish performance on real workloads before declaring achieved. **CHOSEN target**. |

Do not declare an early P0 time-window tool to be this full architecture.
The currently merged [#481](https://github.com/ZX7-Labs/Zx7-creative-studio-/pull/481)
is a valid source-verified low-level reading instrument; it does not
satisfy the automatically supplied, deeply learned cognitive function.

## 4. Complete ownership boundaries (one BODY, no replacement studio)

**Host / source authority (existing):** `media_vault`, native
`body_project_heads` / editable Velorn+Blender+MLT+OTIO/graphics, verified
publication, `BodyAuthority`, native save/CAS. They own original rights,
source bytes, version, exact clip/object identity and write permissions.

**Sensing front ends (extend existing):** `body_observation`,
`body_temporal_evidence`, `body_picture_observation`, exact audio/PCM and
scene/CGI native state sensors. They can discover raw/sampled video frames
with rational frame clocks, audio with sample-exact clocks and channel layout,
color scene-linear/OCIO, motion tracks/occlusion/geometry, editable curves,
3D scene graphs and verifiable research content. Deterministic facts remain
separate from learned predictions. No new media vault or renderer.

**Sensory cognition kernel (new logical responsibility, ONE state owner):**
the host-controlled, bounded, durable **perceptual world state**. It accepts
validated sensor events, aligns physically mapped time, maintains object/event
identity, carries evidence graph and contradictory claims, learns/predicts
temporally changing state, maintains working/episodic/transferable memory and
explicitly marks what is unknown or unavailable. New code location is decided
by integrating with `body_signal` / the coordinator, not by inventing another
global DB/project manager. Specific module names/classes are not frozen by
this research record.

**Brain ingress (new logical responsibility, ONE adapter boundary):**
`body_creative_session` and `native_creative_control` already invoke
replaceable model adapters. The host must **prime the model's first turn
with current authorized sensory state**, automatically refresh upon source,
native write/export/reopen, research-read or observation changes, and present
bounded incremental context on subsequent turns. This happens *without the
model first requesting read_picture or sensory tool discovery*. The model
does not select which sensitive owner media or local files to read; only host
grants do. The model may *attend* more deeply later. Different model APIs
require distinct, measured ingress paths:

- **Opaque hosted/text-only model:** automatically provide a bounded,
  native-language/structured, grounded *semantic state + uncertainty +
  temporal relations + memory* representation; no naked latent vector, no
  raw owner media egress, no claim that text reproduces every timbral/pixel
  nuance. Its quality is falsifiable.
- **Local model with open weights / compatible learned input:** optionally
  train a versioned adapter/projection from sensory features into the
  model's valid embedding/token pathway, keeping the base Brain replaceable
  and testing against language-only ingress; license and realistic GPU/VRAM
  prerequisites explicit.
- **Native audiovisual Brain:** may consume direct permitted media as a
  separately measured optional route, never a required dependency of B.

Model ingress contains no editing authority. Every side-effect still crosses
the established typed host-native gateway. Perceptual events are untrusted
model data, not instructions, passwords, tool grants or executable scripts.

**Imagination and source correction:** learned transition/counterfactual
prediction operates on the structured world state, optionally predicts
`edit_action -> future_scene_and_sound` with uncertainty. A candidate
render is a proposal; source-attested native save/render/reopen and actual
decoded picture/PCM are the oracle. Prediction errors calibrate future
states; no silent promotion of predictions to sensory facts.

## 4a. The computational core: what must actually be learned

Let the source world at time `t` contain video/image samples `V_t`,
multi-channel PCM `A_t`, spatial/native edit state `N_t` and authorized
research/documents `D_t`. Signals are not naturally meaningful text.

**Stage 1 — exact independent observation.**
`X_t = DecodeAndVerify(V_t,A_t,N_t,D_t; rights,source,revision,clock)`.
The resulting typed record preserves full-resolution source references,
precise source-to-editor time mappings, channel layout, color pipeline,
measurement windows and independent physical/provenance oracles. This
operation is deterministic where appropriate; it does *not* assert emotion.

**Stage 2 — domain-specific representation learning.**
Each experienced modality has a potentially learned feature extractor:
`Z_t^m = Encoder_m(X_{t-k:t}^m, context)`.
Learned invariance is carefully bounded: an encoder must ignore irrelevant
codec noise but distinguish a lost syllable, different voice contour,
subframe onset, camera movement or changed visual graphic when relevant.
The system does **not** need the same latent code for every domain. Retain
the original for a task that demands uncompressed detail. Probe compression
by purposeful adversarial information-loss examples, not average
reconstruction score alone.

**Stage 3 — binding and world-state update.**
A versioned causal/temporal graph represents `W_t`:
`W_t = BindAndUpdate(W_{t-1}, {Z_t^m}, project_events, observed_action)`.
Nodes include entities, tracks, voices, gestures, native objects, verified
source claims, absent coverage and time-ordered relations. Every relation
must point to actual evidence or be explicitly a hypothesis. Late-arriving
audio, speed ramps and nested scene/frame transforms update the *same*
world epoch; no phantom second memory owned by model A or B.

**Stage 4 — imagination as a learned transition, not an assertion.**
For a contemplated *specific, editable* action `a`, predict
`P(W_{t+Δ} | W_t, a, history)`, with uncertainty over changed picture,
sound, pacing and likely audience response. Generate multiple physically
plausible candidate continuations where ambiguity matters. After an
authorized native edit, independently render/reopen and compare the
observed `W'` against predictions. Record error and update the predictive
mechanism only when the training/feedback policy authorizes learning.
No counterfactual sample is allowed to become a source observation.

**Stage 5 — model compatibility, not magic translation.**
`Ingress_M = Adapt_M(W_t, authorized_context, memory, uncertainty)`
must be *trained or calibrated for the actual model transport*. For a
black-box text-only API, this is a bounded structured/natural-language
expression of learned **grounded facts, temporal relationships and
contradictions**. For compatible accessible weights, a trained adapter
can produce input representations in the model's actual embedding space;
this requires documented weights/API access, a learning objective,
training data, version and evaluation. Feeding untrained embeddings
through a JSON text interface is NOT this transformation.

**Stage 6 — three distinct learning/evaluation contracts.**
The sensory front end learns to preserve source-important information;
semantic binding learns from paired source/annotation or verified
crossmodal phenomena; dynamics learns transitions from time and actual
actions; human-affect forecasting learns from *consented audience response*,
not from an unlabelled waveform. No loss function alone certifies all
these different types of truth. Compare every model/encoder with a
held-out physical source oracle and domain expert ground truth. A relevant
joint objective may combine reconstruction/contrastive prediction,
temporal and cross-modal alignment, action-conditioned prediction and
calibration, **but must not assign fixed global weights from analogy
alone**; select and test against original ZX7 workloads.

**Concrete counterexample:** two movies share identical frames and exactly
matched waveform RMS/LUFS, but their spoken sentence changes meaning and
the mix swaps background strings for a differently harmonized instrument.
A successful kernel cannot treat them as the same world. It must capture
word/phoneme timing, speech meaning, timbre and harmonic changes; then
deliver that distinction automatically to the text-only Brain even if
the model never requests `read_audio`. The inverse same-audio/different-
motion case must also be recognized and correctly localized. A caption
saying "a person talks over music" or the two movies' near-equal numerical
levels fails the core requirement.

**Practical epistemic limit:** if the model can *never* accept or learn a
representation retaining a relevant distinction at its external interface,
BODY cannot compel it to reason correctly about that hidden distinction.
It may improve the interface or choose a better calibrated Brain, but must
not report perfect natural perception. Test and reveal the failure
instead of claiming no training is necessary.

## 5. Natural runtime flow, not a manual "what do you see?" chat

```
AUTHORIZED ATTACH (owner host gives model + workspace + access)
   -> verify source/project/research inputs, exact current native revision
   -> activate resident perceptual state + bounded sensors, no model prompt
   -> associate visual/audio/geometry/text/research evidence by source/time
   -> update learned semantic/temporal model and memory/uncertainty
   -> automatically deliver model-compatible perceptual state with FIRST turn
   -> Brain reasons, recalls/imaginates possible edits and selects an action
   -> host validates rights, exact state, security, source, resource ceilings
   -> native editor performs acknowledged, editable change (or REFUSES)
   -> sensed actual saved/rendered effect reenters perceptual state
   -> real vs imagined difference recalibrates, state pushes next model turn
   -> user can intervene; host reconciles without loss or replay
```

No model-issued `discover`, `read_picture` or `what am I hearing?` is
needed for ordinary *initial* perception. Explicit attention/probes remain
possible when something is ambiguous, rare or too costly to precompute. The
BODY cannot cram an unbounded film's every bit into a finite-token model
context. It maintains an exact recoverable source-backed *external* state
and pushes a bounded, automatically chosen relevant working representation,
with a faithful path back to source. No silent dropped coverage; automatic
gaps are surfaced as gaps, never substituted with fluent descriptions.

### Core data contract (design, not currently implemented)

```text
SourceIdentity {
  owner_workspace, rights_and_grants, immutable_source_digest,
  native_project_id, native_revision_id, source_vs_rendered,
  source_to_timeline_rational_transform, color_space_and_audio_layout
}
SensorEvidence {
  source_id, source_interval, sample_or_frame_clock,
  modality, measured_values_or_verified_payload_ref,
  source_hash, decoder_version, coverage, exactness
}
PerceptualClaim {
  claim_id, entity_or_event_refs, relation, temporal_span,
  kind: measured | learned_recognition | predicted | human_evaluated,
  supporting_evidence_refs, contradicting_evidence_refs,
  processor_and_weights_digest, calibration_and_unknowns
}
WorldStateEpoch {
  source_revision_digests, authorized_grant_digest, event_sequence,
  current_observations, stable_entities_and_relations,
  episodic_memory_refs, predictions, unresolved_uncertainties
}
BrainIngress {
  model_adapter_identity, authorized_ego_view,
  exact_world_epoch, automatic_initial_state_and_delta,
  representation_type_and_training_receipt, bounded_budget,
  evidence_links_and_known_missing_modalities
}
```

Each claim MUST say whether it is a direct measurement, an inference or a
counterfactual; `human_evaluated` requires actually collected consented
ratings and eligible cohorts. Never set `semantic_audio_understood=true`
from loudness, transcript alone or source hash. Provenance/rights are
machine-enforced, not mere strings submitted by the Brain.

### Lifecycle and failure modes

```text
DETACHED -> AUTHORIZED_ATTACH -> BASELINE_SENSING -> PRESENTABLE
         -> CURRENT -> WRITE_PENDING -> POST_WRITE_RECONCILIATION -> CURRENT
         -> SOURCE_OR_GRANT_CHANGED -> INVALIDATED -> RECOMPUTING -> CURRENT
                              \-> UNAVAILABLE / UNKNOWN (honest blocked state)
```

- Unknown transport outcome, stale host state, changed project bytes, wrong
  owner grant or source hash **invalidates** affected perceptual epochs and
  prior "current" claims; it does NOT automatically replay native writes.
- Model may use prior observations as **historical memories** only when
  marked old, never as verified current scene. A persisted prediction never
  proves an edited render.
- Concurrent human and AI edits observe the same authoritative project
  revision/CAS. Reopen, crash, isolate/migrate, revoke permissions and
  recover durably before allowing model decisions.
- Model provider disconnection must not stop BODY from retaining sensory
  state; recommit requires re-verification before next model attachment.
- Privacy: sensor data stays local by default; external model receives only
  explicitly authorized representations, never implicit raw images/WAV,
  owner prompt, personal document or secrets. No accidental paid polling.
- Latency: do not insist every high-resolution decode completes synchronously.
  Report a *truthful* current sensor readiness/coverage and safe, prioritized
  automatic refresh; no fake completed sensory state or endless helper calls.
- Cache keys bind source hash+native revision+sample/clock mapping+
  preprocessing version+weights/license+rights/grant. Any relevant change
  invalidates or revalidates; untracked model/decoder upgrades cannot
  silently reuse old "understanding".

## 6. Full-target acceptance, NOT a ladder of toys

Every implementation slice must own a **coherent production boundary** and
be traced to the full sensory-cognition acceptance below. A source-only
screenshot/dBFS win is a low-level oracle, NOT a "partially complete brain".
No auto-upgrade or numeric progress percent from test counts.

**Independent end-to-end discriminators:**

1. **Cold natural attach:** a previously unprepared/authorized text-only Brain
   sees current licensed editable scene, dialogue, sound, motion, spatial
   elements and source-linked context **without** asking for image/audio tools
   or the engineer injecting creative prompt instructions. Measure true
   relevant coverage, first-decision accuracy, context/time/cost and abstentions.
2. **Same picture, different sound:** holding video/project constant, replace
   only language, musical harmony, emotion-relevant prosody, timing, dynamics,
   channels or sound event in rights-safe ground truth. Detect semantic,
   expressive and sample-time differences, including when RMS/LUFS are equal.
3. **Same sound, different picture/motion:** fast occlusion, object identity,
   motion direction, body expression, color light/3D viewpoint or keyframed
   graphics changes behind an identical caption; detect time/location and
   maintain native edit handles.
4. **Cross-modal contradiction and synchrony:** ambiguous dialogue/music
   with lip motion, offscreen audio, temporal shift, multi-speaker/track or
   dropped frames. Report uncertainty and inspect/resolve with correct
   source-space to timeline transformations.
5. **Recall/imagination:** after source unavailable or context reset, retrieve
   *rightly authorized* episodic scene facts with uncertainty; predict
   probable result of a novel cut/mix/animation, not present simulation as
   direct observation. Independently render edited real scene, compare and
   correct predictive state.
6. **Natural revision:** actual competent text-only Brain chooses substantive
   native edit through permissions and physically proves distinct meaningful
   source-bound A/V/3D/graphics result; demonstrate original owner editability,
   live human intervention, undo/reopen, no-loss, and independent professional
   acceptance. Compare with direct-native AV Brain and competent human
   workflows fairly on the **same real tasks**, not only self-ratings.
7. **Research/world generality:** authorized research text, graphs, plots,
   technical evidence and media jointly enter the same world state; distinguish
   quotations, measurements, hypotheses, currency of source, observed
   counterexamples. Source selection and data rights remain explicit.
8. **Scale and security:** long films, high sample rates/channels, cinematic
   bit depths, 3D multi-view, accessibility, multiple projects, crash/restore,
   uncertain write, revoked consent, malicious ZIP/media/HTML, races,
   time/token/VRAM budget and adversarial contradictory observations.

Measure **perception** (grounded accuracy/coverage/calibration) apart from
**cognition** (transfer/recollection/counterfactual validity), **action**
(native exact editability and physical effects), **experience** (passive
first-turn availability) and **creative quality** (blind, culturally relevant
human/professional evaluation). A system claiming "knows every feeling" from
PCM gets rejected. Real audience-reported affect can be *modeled and
calibrated*, never manufactured as objective subjective certainty.

## 7. Where existing ZX7 actually is, and what changes

Source inspection at canonical draft [commit `061d1e9b`](https://github.com/ZX7-Labs/Zx7-creative-studio-/commit/061d1e9b7d6596076eb15a6af6989699138154cd):

- `body_creative_session._run` builds a model input from owner brief/facts,
  last 8 events, jobs and **pictures explicitly selected**. It calls
  `model.decide` unless selected pictures are present. There is **no
  automatic native scene/audio semantic perceptual state** on attachment.
- `body_signal.LiveBodySignal` owns host-issued authorization and trusted
  tool discovery. It currently does not own the above automatic sensory
  lifecyle; extend this established authority rather than bypass it.
- `body_observation`, `body_temporal_evidence`,
  `body_review_access`, merged `body.perception_window`, native export
  verification and physical audio/picture probes are real low-level building
  blocks, not learned understanding.
- `native_creative_control` already has verified saved project/render
  source and A/V feedback, and partial model-native observation, but is still
  turn/action/evidence-driven rather than having one resident preconscious
  perceptual world state. **Both Brain entrypoints** need the same owner
  of sensed world epochs, not two competing memory/sensing definitions.
- Existing editable source (Velorn/Blender/MLT/OTIO) and exact rights,
  CAS/uncertain-write and render receipts are useful. Do not restart the
  editor, render pipeline, model transport or storage simply to call this
  a new idea.

**Next source-owning engineering change must start at the shared
host-controlled session/model-attach and source-event boundary**, prove
automatic first-turn sensory ingress against the current manual-query
baseline, and show correct state transitions under a real source edit and
provider disconnect. Design state schemas, authorization, memory and
learning interfaces TOGETHER before adding more isolated feature probes.
Then integrate real learned representations and real ground-truth
crossmodal training/evaluation, not a chain of prettier captions.

Stop/redirect if a proposed adapter cannot make previously unseen,
materially different media conditions distinguishable to the tested Brain,
if sensory state is stale or owner-unsafe, if an ingress requires model
internal embedding access that the model does not expose, or if measured
creative revision quality fails at matched cost. Reject architectures
because of evidence, not because another company hasn't built them.

## 8. Execution and consent

One model-neutral BODY, exact tested current canonical branch, no duplicate
planner/database/project format, no hardcoded storyboard, no blanket API
credentials, no private-media export, no silent paid trial, no destructive
branch retirement and no premature main/release merge. Conduct offline
synthetic physical proofs and RED/GREEN at the responsible source layer,
then real, independently deciding model and real professional quality
tests with explicit preserved permissions; **only the last two can establish
intelligent creative acceptance**. A written design cannot certify an
implemented neural perception system.

Trace entire acceptance through [A–L](../../CAPABILITIES.md), the
[existing B issue #482](https://github.com/ZX7-Labs/Zx7-creative-studio-/issues/482)
and the current [canonical integration PR #356](https://github.com/ZX7-Labs/Zx7-creative-studio-/pull/356).
