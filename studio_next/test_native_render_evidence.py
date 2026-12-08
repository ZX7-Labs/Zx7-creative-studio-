"""The A/V release gate must keep review and revision on the same renders."""
import unittest

from studio_next.native_render_evidence import (
    reviewed_render_pair, reviewed_native_snapshot_hashes, reviewed_native_media_hashes)


class ReviewedAVPairTests(unittest.TestCase):
    def events(self):
        def write(tool, **fields):
            return dict(kind="native_tool_result", tool=tool,
                        host_application_write_acknowledged=True, **fields)

        def render(path, digest, images):
            scope = {"native_export_destination_sha256": path}
            def read(tool, **fields):
                return dict(kind="native_tool_result", tool=tool, **scope, **fields)
            return [
                write("export_timeline", native_export_timeline_sha256="timeline", **scope),
                read("zx7_verify_native_export", independently_verified_export_sha256=digest,
                     native_av_review=[6]),
                read("zx7_observe_verified_export_samples", observed_export_sha256=digest,
                     image_sha256=images, native_av_review=[1, 4]),
                read("zx7_observe_verified_export_audio_timeline", observed_export_sha256=digest,
                     native_av_review=[0, 6], native_av_pcm_sha256="c" * 64),
            ]

        return (render("before", "a" * 64, ["a" * 64, "b" * 64]) +
                [write("update_text_clip")] + render("after", "b" * 64, ["d" * 64, "b" * 64]))

    def test_current_comparison_explains_picture_only_change_and_expires(self):
        from studio_next.native_render_evidence import reviewed_av_comparison
        events = self.events()
        revisions = {"update_text_clip"}
        expected = {"matched_picture_seconds": [1, 4],
                    "sampled_picture_changed": True,
                    "comparable_audio_window_seconds": [0, 6],
                    "decoded_audio_changed": False}
        self.assertEqual(reviewed_av_comparison(events, revisions), expected)
        for invalidation in (
            dict(events[4]),
            dict(events[8], kind="native_read_tool_reported_error"),
            dict(events[6], independently_verified_export_sha256="f" * 64),
        ):
            self.assertIsNone(reviewed_av_comparison(events + [invalidation], revisions))
        self.assertIsNone(reviewed_av_comparison(events[:-1], revisions))
        events[7]["native_av_review"] = [0.5, 3.5]
        self.assertIsNone(reviewed_av_comparison(events, revisions))
        events[8]["native_av_pcm_sha256"] = "d" * 64
        self.assertEqual(reviewed_av_comparison(events, revisions), {
            **expected, "matched_picture_seconds": [],
            "sampled_picture_changed": None, "decoded_audio_changed": True})

    def test_container_only_change_does_not_prove_audiovisual_revision(self):
        events = self.events()
        revisions = {"update_text_clip"}
        events[7]["image_sha256"] = events[2]["image_sha256"]
        self.assertIsNone(reviewed_render_pair(events, revisions, audiovisual=True))
        self.assertIsNotNone(reviewed_render_pair(events, revisions))

        events[7]["native_av_review"] = [0.5, 3.5]
        events[7]["image_sha256"] = ["e" * 64, "f" * 64]
        self.assertIsNone(reviewed_render_pair(events, revisions, audiovisual=True))

        events[8]["native_av_pcm_sha256"] = "d" * 64
        self.assertIsNotNone(reviewed_render_pair(events, revisions, audiovisual=True))

    def test_both_exports_require_matching_timed_picture_and_audio(self):
        events = self.events()
        revisions = {"update_text_clip"}
        self.assertEqual(len(reviewed_render_pair(events, revisions, audiovisual=True)), 2)
        for index, overrides in (
            (3, {"native_av_review": None}),
            (3, {"native_av_review": [0, 0.25]}),
            (3, {"native_export_destination_sha256": "other"}),
            (3, {"observed_export_sha256": "b" * 64}),
            (2, {"native_av_review": [1, 1.01]}),
            (7, {"tool": "zx7_observe_verified_export_frame", "native_av_review": None}),
            (8, {"kind": "native_read_tool_reported_error"}),
        ):
            with self.subTest(index=index, overrides=overrides):
                changed = [dict(event) for event in events]
                changed[index].update(overrides)
                self.assertIsNone(reviewed_render_pair(changed, revisions, audiovisual=True))
                self.assertIsNotNone(reviewed_render_pair(changed, revisions))

    def test_genuine_model_disjoint_review_seconds_are_not_auditable_without_reference(self):
        """2026-11-17 failed 120B G1: picture A at 1/3/5, picture B at
        0.5/2.6/4.7 and unchanged PCM; do NOT falsely accept this pair.
        Expose only A's actual trusted sample times for a new model-selected
        read against B; never synthesize an observation or creative action.
        """
        from studio_next.native_render_evidence import reviewed_av_reference_frame_times
        events = self.events()
        events[2]["native_av_review"] = [1, 3]
        events[2]["image_sha256"] = ["a" * 64, "b" * 64]
        events[7]["native_av_review"] = [0.5, 2.6]
        events[7]["image_sha256"] = ["d" * 64, "e" * 64]
        self.assertIsNone(reviewed_render_pair(events, {"update_text_clip"}, audiovisual=True))
        self.assertEqual(reviewed_av_reference_frame_times(events, {"update_text_clip"}), [1, 3])
        self.assertIsNone(reviewed_av_reference_frame_times(events[:6], {"update_text_clip"}))
        # The Brain may choose a genuine second same-time read; this test
        # simulates only the host proof grammar, not a real decoded event.
        events[7]["native_av_review"] = [1, 3]
        self.assertIsNotNone(reviewed_render_pair(events, {"update_text_clip"}, audiovisual=True))
        self.assertIsNone(reviewed_av_reference_frame_times(events, {"update_text_clip"}))

    def test_reference_times_fail_closed_on_unrelated_scope_or_unverified_mutation(self):
        from studio_next.native_render_evidence import reviewed_av_reference_frame_times
        events = self.events()
        events[7]["native_av_review"] = [0.5, 4.5]
        self.assertEqual(reviewed_av_reference_frame_times(events, {"update_text_clip"}), [1, 4])
        mismatched = [dict(e) for e in events]
        mismatched[5]["native_export_timeline_sha256"] = "different-timeline"
        self.assertIsNone(reviewed_av_reference_frame_times(mismatched, {"update_text_clip"}))
        # A fresh native write before the model performs matching observation
        # invalidates the old physical export; no timestamps remain admitted.
        changed = events + [{"kind": "native_tool_result", "tool": "add_text_clip",
                             "host_application_write_acknowledged": True}]
        self.assertIsNone(reviewed_av_reference_frame_times(changed, {"update_text_clip"}))
        failed = events + [{"kind": "native_read_tool_reported_error",
                            "tool": "zx7_verify_native_export",
                            "native_export_destination_sha256": "after"}]
        self.assertIsNone(reviewed_av_reference_frame_times(failed, {"update_text_clip"}))

    def test_matching_frame_reference_stays_inside_revised_duration(self):
        from studio_next.native_render_evidence import reviewed_av_reference_frame_times
        revisions = {"update_text_clip"}
        events = self.events()[:7]
        # A legitimate model-selected cut can shorten a six-second export.
        # The prior 4s sample is at/past EOF of the revised four-second cut.
        events[6]["native_av_review"] = [4]
        self.assertIsNone(reviewed_av_reference_frame_times(events, revisions))
        # Keep only already-observed times that remain valid, never invent
        # a replacement timestamp or imply an impossible observation.
        events[2]["native_av_review"] = [0.5, 2, 4]
        events[2]["image_sha256"] = ["a" * 64, "b" * 64, "c" * 64]
        self.assertEqual(reviewed_av_reference_frame_times(events, revisions), [0.5, 2])
        events[6]["native_av_review"] = [6]
        self.assertEqual(reviewed_av_reference_frame_times(events, revisions), [0.5, 2, 4])

    def test_matching_reference_requires_current_duration_and_coverage(self):
        from studio_next.native_render_evidence import reviewed_av_reference_frame_times
        revisions = {"update_text_clip"}
        events = self.events()[:7]
        for metadata in (None, [0], [12]):
            with self.subTest(metadata=metadata):
                changed = [dict(event) for event in events]
                changed[6]["native_av_review"] = metadata
                self.assertIsNone(reviewed_av_reference_frame_times(changed, revisions))
        self.assertEqual(reviewed_av_reference_frame_times(events, revisions), [1, 4])

    def test_duplicate_verified_revision_is_a_fact_not_a_new_review(self):
        from studio_next.native_render_evidence import reviewed_av_duplicate_export
        events = self.events()
        # Failed real trial #45945314825: separate destination, identical
        # bytes after a native write. Report the identity before another read.
        events[6]["independently_verified_export_sha256"] = "a" * 64
        prior = events[:7]
        revisions = {"update_text_clip"}
        self.assertTrue(reviewed_av_duplicate_export(prior, revisions))
        self.assertIsNone(reviewed_render_pair(prior, revisions, audiovisual=True))
        self.assertFalse(reviewed_av_duplicate_export(prior[:6], revisions))
        self.assertFalse(reviewed_av_duplicate_export(self.events()[:7], revisions))
        for changed in (
            [e for i, e in enumerate(prior) if i != 3],
            [dict(e, native_export_timeline_sha256="other") if i == 5 else e
             for i, e in enumerate(prior)],
            prior + [dict(prior[-1], kind="native_read_tool_reported_error")],
            prior + [dict(prior[4])],
        ):
            self.assertFalse(reviewed_av_duplicate_export(changed, revisions))

    def test_uncertain_native_mutation_cannot_leave_reviewed_av_pair_current(self):
        from studio_next.native_render_evidence import reviewed_av_comparison
        events = self.events()
        roles = {"update_text_clip"}
        self.assertIsNotNone(reviewed_render_pair(events, roles, audiovisual=True))
        self.assertIsNotNone(reviewed_av_comparison(events, roles))
        # Actual native controller can terminate after an unconfirmed write,
        # or a failed application RPC with reconciliation mandatory. A previous
        # two-export result is now historical, NOT current release evidence.
        for kind in ("native_tool_uncertain_outcome",
                     "native_tool_reported_error"):
            with self.subTest(kind=kind):
                changed = events + [{"kind": kind, "tool": "update_text_clip",
                                     "must_reconcile_native_state": True,
                                     "no_automatic_retry": True}]
                self.assertIsNone(reviewed_render_pair(changed, roles, audiovisual=True))
                self.assertIsNone(reviewed_render_pair(changed, roles))
                self.assertIsNone(reviewed_av_comparison(changed, roles))
        # A known pre-dispatch schema refusal has no native side effect.
        safe = events + [{"kind": "model_action_rejected",
                          "tool": "update_text_clip", "no_native_dispatch": True}]
        self.assertIsNotNone(reviewed_render_pair(safe, roles, audiovisual=True))

    def test_fresh_full_review_after_uncertain_native_write_can_requalify(self):
        # The state machine revokes only CURRENT evidence, not the ability to
        # recover. A completely new source-bound first/revised pair must
        # still qualify on fresh destinations after an actual reinspection.
        original = self.events()
        revision_roles = {"update_text_clip"}
        uncertain = {"kind": "native_tool_uncertain_outcome",
                     "tool": "update_text_clip", "must_reconcile_native_state": True}
        events = original + [uncertain]
        self.assertIsNone(reviewed_render_pair(events, revision_roles, audiovisual=True))
        for item in original:
            copied = dict(item)
            if copied.get("native_export_destination_sha256") == "before":
                copied["native_export_destination_sha256"] = "reconciled-first"
            elif copied.get("native_export_destination_sha256") == "after":
                copied["native_export_destination_sha256"] = "reconciled-revised"
            events.append(copied)
        current = reviewed_render_pair(events, revision_roles, audiovisual=True)
        self.assertIsNotNone(current)
        self.assertEqual([item["destination_sha256"] for item in current],
                         ["reconciled-first", "reconciled-revised"])

    def test_a_failed_later_audio_read_revokes_a_previously_complete_pair(self):
        events = self.events()
        events.append({**events[-1], "kind": "native_read_tool_reported_error"})
        self.assertIsNone(reviewed_render_pair(events, {"update_text_clip"}, audiovisual=True))


class RenderTimeNativeSourceCustodyTests(unittest.TestCase):
    """Only host-observed render receipts may identify the paired saved sources."""

    def setUp(self):
        self.pair = [
            {"destination_sha256": "1" * 64, "export_sha256": "a" * 64,
             "timeline_sha256": "f" * 64},
            {"destination_sha256": "2" * 64, "export_sha256": "b" * 64,
             "timeline_sha256": "f" * 64},
        ]
        self.events = [
            {"kind": "native_tool_result", "tool": "export_timeline",
             "host_application_write_acknowledged": True,
             "native_export_destination_sha256": b["destination_sha256"],
             "native_export_timeline_sha256": b["timeline_sha256"],
             "native_render_saved_project_sha256": digest,
             "native_render_options_sha256": "e" * 64,
             "native_render_media_sha256": "6" * 64}
            for b, digest in zip(self.pair, ("3" * 64, "4" * 64), strict=True)
        ]

    def test_exact_original_and_revised_native_snapshot_digests_are_returned(self):
        self.assertEqual(
            reviewed_native_snapshot_hashes(self.events, self.pair),
            ["3" * 64, "4" * 64])

    def test_media_digests_for_exact_original_and_revised_native_renders(self):
        self.assertEqual(reviewed_native_media_hashes(self.events, self.pair),
                         ["6" * 64, "6" * 64])
        for candidate in (None, "not-a-sha", "x" * 64):
            with self.subTest(candidate=candidate):
                changed = [dict(event) for event in self.events]
                changed[1]["native_render_media_sha256"] = candidate
                self.assertIsNone(reviewed_native_media_hashes(changed, self.pair))
        after = dict(self.events[0])
        after.pop("native_render_media_sha256")
        self.assertIsNone(reviewed_native_media_hashes(self.events + [after], self.pair))

    def test_missing_or_forged_render_capture_fails_closed(self):
        self.assertIsNone(reviewed_native_snapshot_hashes(self.events[:-1], self.pair))
        for field, changed in (
            ("native_export_timeline_sha256", "5" * 64),
            ("native_render_saved_project_sha256", None),
            ("native_render_saved_project_sha256", "bad"),
            ("native_render_options_sha256", None),
            ("host_application_write_acknowledged", False),
        ):
            with self.subTest(field=field):
                altered = [dict(event) for event in self.events]
                altered[0][field] = changed
                self.assertIsNone(reviewed_native_snapshot_hashes(altered, self.pair))
        forged = [dict(e) for e in self.events]
        forged[1]["native_render_saved_project_sha256"] = "3" * 64
        self.assertIsNone(reviewed_native_snapshot_hashes(forged, self.pair))

    def test_later_render_without_host_source_receipt_invalidates_old_snapshot(self):
        after = dict(self.events[0])
        after.pop("native_render_saved_project_sha256")
        self.assertIsNone(
            reviewed_native_snapshot_hashes(self.events + [after], self.pair))

    def test_uncertain_write_revokes_current_pair_but_preserves_render_time_forensics(self):
        # A failed later native write makes the preceding pair NOT CURRENT;
        # it cannot retroactively alter hash-attested snapshot bytes already
        # sealed at render time. Preserve both historical native and media
        # fingerprints for independent failure investigations.
        self.assertEqual(reviewed_native_snapshot_hashes(self.events, self.pair),
                         ["3" * 64, "4" * 64])
        for kind in ("native_tool_uncertain_outcome", "native_tool_reported_error"):
            with self.subTest(kind=kind):
                historical = self.events + [{"kind": kind, "tool": "update_text_clip",
                                             "must_reconcile_native_state": True}]
                self.assertEqual(reviewed_native_snapshot_hashes(historical, self.pair),
                                 ["3" * 64, "4" * 64])
                self.assertEqual(reviewed_native_media_hashes(historical, self.pair),
                                 ["6" * 64, "6" * 64])
        safe = self.events + [{"kind": "model_action_rejected",
                               "no_native_dispatch": True}]
        self.assertEqual(reviewed_native_media_hashes(safe, self.pair),
                         ["6" * 64, "6" * 64])

    def test_wrong_pair_shape_is_not_treated_as_success(self):
        for pair in (None, [], self.pair[:1],
                     [{**self.pair[0], "timeline_sha256": "9" * 64}, self.pair[1]],
                     [{**self.pair[0], "destination_sha256": "missing"}, self.pair[1]]):
            with self.subTest(pair=pair):
                self.assertIsNone(reviewed_native_snapshot_hashes(self.events, pair))


class UncertainNativeWriteInvalidatesModelVisibleExportEvidence(unittest.TestCase):
    """Actual saved export receipts stop being CURRENT after ambiguous writes.

    This tests the Brain's model-visible export view against the same
    fail-closed uncertainty boundary used by reviewed_render_pair.
    Nothing is retried or dispatched to an editor/model.
    """

    def controller(self):
        from studio_next.native_creative_control import NativeCreativeControl
        from studio_next.test_native_creative_control import FakeSession, ScriptedModel, decision
        from studio_next.native_render_evidence import REVIEWED_AV_PAIR, REVIEWED_RENDER_PAIR

        control = NativeCreativeControl(
            FakeSession(), ScriptedModel([decision("discover")]),
            host_tool_access={
                "export_timeline": "write", "update_text_clip": "write",
                "zx7_verify_native_export": "read",
                "zx7_observe_verified_export_samples": "read",
                "zx7_observe_verified_export_audio_timeline": "read",
            },
            required_evidence=(REVIEWED_RENDER_PAIR, REVIEWED_AV_PAIR),
            host_content_revision_tools=("update_text_clip",))
        control.events.extend(ReviewedAVPairTests().events())
        control._verified_exports.update(("a" * 64, "b" * 64))
        return control

    def test_uncertain_native_writes_revoke_current_picture_sound_and_export_counts(self):
        for kind in ("native_tool_uncertain_outcome", "native_tool_reported_error"):
            with self.subTest(kind=kind):
                control = self.controller()
                previous = control._current_export_evidence()
                self.assertEqual(previous["current_verified"], {"b" * 64})
                self.assertEqual(previous["current_full_audio"], {"b" * 64})
                self.assertEqual(previous["current_timed_frames"], {"b" * 64})

                control.events.append({
                    "kind": kind, "tool": "update_text_clip",
                    "must_reconcile_native_state": True, "no_automatic_retry": True,
                })
                current = control._current_export_evidence()
                for key in ("current_verified", "current_frames",
                            "current_timed_frames", "current_full_audio",
                            "current_short_av_exports",
                            "current_verified_destinations"):
                    self.assertEqual(current[key], set(), key)
                self.assertEqual(current["current_verified_output_count"], 0)
                self.assertEqual(current["same_export_reverification_count"], 0)

    def test_old_file_reverification_does_not_restore_current_after_unknown_write(self):
        control = self.controller()
        last_export_ack = dict(control.events[5])
        last_verify = dict(control.events[6])
        control.events.append({
            "kind": "native_tool_uncertain_outcome", "tool": "update_text_clip",
            "must_reconcile_native_state": True,
        })
        # A read of the old MP4's unchanged bytes is NOT reconciliation of
        # the potentially altered editable project/source after an uncertain write.
        control.events.append(last_verify)
        self.assertEqual(control._current_export_evidence()["current_verified"], set())
        self.assertIsNone(reviewed_render_pair(
            control.events, {"update_text_clip"}, audiovisual=True))

        # A fresh exact source-bound export ACK followed by physical verification
        # can establish new CURRENT mechanical evidence; no model success inferred.
        control.events.extend((last_export_ack, last_verify))
        self.assertEqual(control._current_export_evidence()["current_verified"],
                         {"b" * 64})


    def test_unknown_native_mutation_revokes_saved_export_anchor(self):
        """A prior save ACK cannot authorize export after an uncertain edit."""
        for kind in ("native_tool_uncertain_outcome", "native_tool_reported_error"):
            with self.subTest(kind=kind):
                control = self.controller()
                control.events.clear()
                control._capture_render_project = lambda *_: None
                control._explicit_render_save_identity = (
                    "/synthetic/saved-project", "saved-revision")
                save = {
                    "kind": "native_tool_result", "tool": "save_project",
                    "host_application_write_acknowledged": True,
                }
                control.events.append(save)
                self.assertTrue(control._source_bound_render_save_current())
                self.assertTrue(control._host_write_already_acknowledged("save_project"))
                control.events.append({
                    "kind": kind, "tool": "update_text_clip",
                    "must_reconcile_native_state": True,
                })
                self.assertFalse(control._source_bound_render_save_current())
                self.assertFalse(control._host_write_already_acknowledged("save_project"))
                # A new explicitly acknowledged save can reestablish the
                # saved-project readiness. A retry is never auto-dispatched.
                control.events.append(dict(save))
                self.assertTrue(control._source_bound_render_save_current())

    def test_rejected_before_dispatch_preserves_existing_review_receipts(self):
        control = self.controller()
        control.events.append({
            "kind": "model_action_rejected", "tool": "update_text_clip",
            "no_native_dispatch": True,
        })
        self.assertEqual(control._current_export_evidence()["current_verified"],
                         {"b" * 64})
        self.assertIsNotNone(reviewed_render_pair(
            control.events, {"update_text_clip"}, audiovisual=True))
