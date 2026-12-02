"""Read-only redacted model decision-budget test; never claims creative acceptance."""
import json
import unittest
from scripts.native_trial_turn_budget import summarize_trial_decisions

def evt(n, kind, **kwargs):
    return {"sequence":n,"kind":kind,**kwargs}

class ModelBudgetForensicsTests(unittest.TestCase):
    def evaluation(self, **kwargs):
        return {"qualification_turn_cap":20,
                "first_native_av_export_qualified":True,
                "qualified_export_sha256":"a"*64,
                "host_evidence_satisfied":False,
                "reviewed_native_audiovisual_pair":None,
                "status":"turn_budget_exhausted",
                "artistic_quality_approved":False,**kwargs}

    def test_real_event_counts_and_no_secret_fields_ever_appear(self):
        events=[
            evt(0,"session_started"),
            evt(1,"capability_searched",turn=0,measured_model_wall_ms=15,
                query="/private-secret",result_tool_names=["untrusted"]),
            evt(2,"native_tool_schema",turn=1,tool="export_timeline",
                measured_model_wall_ms=20,description="never leak me"),
            evt(3,"native_tool_submitted",turn=2,tool="save_project",measured_model_wall_ms=30),
            evt(4,"native_tool_result",turn=2,tool="save_project",measured_native_mcp_wall_ms=8),
            evt(5,"native_tool_submitted",turn=3,tool="export_timeline",
                measured_model_wall_ms=40,inputs="/private-staged-original"),
            evt(6,"native_tool_result",turn=3,tool="export_timeline",
                measured_native_mcp_wall_ms=1000),
            evt(7,"native_tool_submitted",turn=4,tool="zx7_verify_native_export",
                measured_model_wall_ms=10),
            evt(8,"native_tool_result",turn=4,tool="zx7_verify_native_export",
                measured_native_mcp_wall_ms=45,
                independently_verified_export_sha256="a"*64),
            evt(9,"model_action_rejected",turn=5,measured_model_wall_ms=12,
                validation_keyword="SECRET - invalid model argument"),
            evt(10,"model_finish_rejected",turn=6,measured_model_wall_ms=23),
        ]
        report=summarize_trial_decisions(events,self.evaluation())
        self.assertEqual(report["observed_model_turns"],7)
        self.assertEqual(report["model_wall_ms"],150)
        self.assertEqual(report["native_mcp_wall_ms"],1053)
        self.assertEqual(report["first_export_verified_turn"],4)
        self.assertEqual(report["remaining_model_turn_slots_after_first_export"],15)
        self.assertEqual(report["model_actions"],{"search":1,"describe":1,"invoke":3,
                           "rejected":1,"finish_rejected":1})
        self.assertTrue(report["source_backed_first_export_qualified"])
        self.assertFalse(report["autonomous_reviewed_pair_accepted"])
        self.assertEqual(report["next_gate"],"model_observed_intentional_revised_av")
        text=json.dumps(report)
        for forbidden in ("/private","SECRET","untrusted","never leak me","a"*64):
            self.assertNotIn(forbidden,text)

    def test_double_recorded_timing_counts_once_per_decision(self):
        events=[evt(0,"session_started"),
                evt(1,"native_tool_submitted",turn=0,tool="get_project",
                    measured_model_wall_ms=300),
                evt(2,"native_tool_result",turn=0,tool="get_project",
                    measured_model_wall_ms=300,measured_native_mcp_wall_ms=7),
                evt(3,"native_tool_submitted",turn=1,tool="export_timeline",
                    measured_model_wall_ms=400),
                evt(4,"native_tool_result",turn=1,tool="export_timeline",
                    measured_native_mcp_wall_ms=30)]
        evaluation=self.evaluation()
        evaluation.update(first_native_av_export_qualified=False,qualified_export_sha256=None)
        r=summarize_trial_decisions(events,evaluation)
        self.assertEqual(r["model_wall_ms"],700)
        self.assertEqual(r["native_mcp_wall_ms"],37)
        self.assertIsNone(r["first_export_verified_turn"])
        self.assertEqual(r["model_actions"]["invoke"],2)

    def test_rejects_corrupt_sequences_timings_and_fake_qualification(self):
        base=[evt(0,"session_started"),evt(1,"capability_searched",
               turn=0,measured_model_wall_ms=10)]
        bad=[
          [evt(3,"session_started")],[evt(0,"native_tool_result")],
          base+[evt(4,"native_tool_result",turn=0)],
          base+[evt(2,"model_action_rejected",turn=True)],
          base+[evt(2,"model_action_rejected",turn=0,measured_model_wall_ms=-4)],
          base+[evt(2,"native_tool_result",turn=0,measured_native_mcp_wall_ms=float("nan"))],
        ]
        for events in bad:
            with self.subTest(events=events),self.assertRaises(ValueError):
                summarize_trial_decisions(events,self.evaluation())
        bad_eval=self.evaluation()
        bad_eval["qualified_export_sha256"]="broken"
        with self.assertRaises(ValueError):
            summarize_trial_decisions(base,bad_eval)
        with self.assertRaises(ValueError):
            summarize_trial_decisions(base,{"status":"done"})

    def test_neural_pair_is_not_professional_art_quality(self):
        events=[evt(0,"session_started"),evt(1,"model_finished",turn=0,
                measured_model_wall_ms=100)]
        evaluation=self.evaluation()
        pair=[{"export_sha256":"a"*64,"destination_sha256":"c"*64,
               "timeline_sha256":"e"*64},
              {"export_sha256":"b"*64,"destination_sha256":"d"*64,
               "timeline_sha256":"f"*64}]
        events=[evt(0,"session_started"),
                evt(1,"native_tool_result",turn=0,
                    independently_verified_export_sha256="a"*64),
                evt(2,"native_tool_result",turn=1,
                    independently_verified_export_sha256="b"*64),
                evt(3,"model_finished",turn=2,measured_model_wall_ms=100)]
        evaluation.update(status="model_finished_unverified",
                          host_evidence_satisfied=True,
                          reviewed_native_audiovisual_pair=pair)
        r=summarize_trial_decisions(events,evaluation)
        self.assertTrue(r["autonomous_reviewed_pair_accepted"])
        self.assertFalse(r["professional_creative_quality_approved"])
        evaluation["host_evidence_satisfied"]=False
        self.assertFalse(summarize_trial_decisions(events,evaluation)[
            "autonomous_reviewed_pair_accepted"])
        evaluation["host_evidence_satisfied"]=True
        evaluation["reviewed_native_audiovisual_pair"]=[{},{}]
        self.assertFalse(summarize_trial_decisions(events,evaluation)[
            "autonomous_reviewed_pair_accepted"])
