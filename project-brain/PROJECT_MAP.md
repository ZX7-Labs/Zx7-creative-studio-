# ZX7 source ownership map

This is stable architecture navigation, not current merge status. Read [STATE](STATE.md) and [ledger](EXECUTION_LEDGER.json) for verified runtime facts.

| Responsibility | Existing source owner |
|---|---|
| Owner project, source/rights, publication | `studio_next/media_vault.py`, `body_project_heads.py`, `body_publication.py`, `body_archive.py` |
| Replaceable Brain and model transport | `studio_next/providers.py`, `local_native_structured_model.py`, `nvidia_model.py`, `nvidia_native_tool_model.py` |
| Host-granted execution and durable work | `studio_next/capability_gateway.py`, `capability_attempts.py`, `durable_graph.py`, `body_capability_adapter.py` |
| Native creative control and save/render authority | `studio_next/native_creative_control.py`, `native_editor_session.py`, `native_editor_project.py`, `body_editor_client.py`, `engines/velorn/`, pinned `third_party/velorn` |
| Real editable media and rendering | `studio_next/body_mlt_editor.py`, `body_mlt_render.py`, `body_visual_graph.py`, `body_visual_render.py`, `blender_scene.py`, `composite_mix.py` |
| Observation and independent evidence | `studio_next/native_source_acceptance.py`, `native_render_evidence.py`, `native_creative_audit.py`, `body_editor_frame.py`, `body_picture_observation.py`, `reference_observatory.py` |
| Automatic AI-native perception, learned model ingress and memory (founder B) | **Current lowest-level sources:** \`studio_next/body_observation.py\`, \`body_temporal_evidence.py\`, \`body_review_access.py\`, \`body_sensory.py\` and \`body_signal.py\`. **Model entrypoints:** \`body_creative_session.py\`, \`native_creative_control.py\`; present sessions still require explicit reads. **Not yet built:** single resident perceptual state owner, learned crossmodal grounding, automatically seeded ingress, sensory world memory/dynamics and calibrated native counterfactuals. See [first-principles B decision](EVIDENCE/2026-12-08-FIRST-PRINCIPLES-SENSORY-COGNITION.md); do not introduce a parallel runtime or memory store. |\n| Public research | `studio_next/creative_research.py`, `creative_research_3d.py`, `creative_research_mcp.py` |
| Owner interface and delivery | `studio_next/studio_cli.py`, `body_service.py`, `body_mobile.py`, `body_desktop.py`, `studio_owner_delivery.py` |
| Fixed source-to-acceptance contract | [Build blueprint](../docs/BUILD_BLUEPRINT.md), [A–L](../CAPABILITIES.md) |
| Historical architecture and candidate fabric | [Master Plan](../docs/ZX7_CREATIVE_STUDIO_MASTER_PLAN.md), [architecture](../docs/architecture.md) |

Brain chooses creative actions; BODY owns permissions, native state, actual physical execution and evidence. Numeric sound sensing is not semantic hearing; a native preview is not a verified export. Consent lives only in [BRIEF](BRIEF.md). Do not revive historical architecture or provider strategies from their earlier source snapshots.

[Original full map and inherited source evidence](https://github.com/ZX7-Labs/Zx7-creative-studio-/blob/56b55a6b44bdabd1311b69514a3f5311497339c6/project-brain/PROJECT_MAP.md). [All evidence](EVIDENCE/INDEX.md).
