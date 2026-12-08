"""Agent-controlled CGI boundaries plus actual native simulation/render acceptance."""
import copy
import json
import importlib.util
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from studio_next.blender_scene import validate_blender_shot, Invalid3DShot
from studio_next.body_document_schemas import document_contract, validate_document


def scene():
    return json.loads((Path(__file__).parent/'fixtures/advanced_cgi_physics_shot.json').read_text())


class CGIControlsContracts(unittest.TestCase):
    def test_attested_exr_dispatch_uses_sealed_texture_and_rechecks_withdrawal(self):
        from PIL import Image
        from studio_next.body_cgi import render_cgi_plan
        from studio_next.media_vault import MediaVault, MediaRightsWithdrawn, sha256_file
        from studio_next.test_blender_scene import sample
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            texture=root/"texture.png"
            Image.new("RGB",(8,8),(180,40,10)).save(texture)
            vault=MediaVault(root/"vault")
            ref=vault.ingest(texture,mime="image/png",rights="owner_supplied",
                source_type="owner_upload",source_id="test-texture",
                evidence="Synthetic texture for adapter boundary test",owner_or_generator="owner")
            original=sample()
            original["materials"][2]["base_color_texture"]=texture.name
            plan=root/"plan.json"
            plan.write_text(json.dumps({"scene":original,"assets":[{"name":texture.name,
                "media":{"source":texture.name,"asset_id":ref["asset_id"],
                         "attestation_id":ref["attestation_id"]}}]}))
            # Deliberately stub only the native render boundary; these bytes
            # are NOT physical EXR evidence or admitted to the MediaVault.
            def native(source, workspace, output, *, assets_root, sealed_glb_digests):
                self.assertEqual(sealed_glb_digests,{})
                sealed=assets_root/texture.name
                self.assertNotEqual(sealed,texture)
                self.assertEqual(sha256_file(sealed),ref["asset_id"])
                self.assertEqual(sealed.stat().st_mode & 0o777,0o400)
                self.assertEqual(json.loads(source.read_text()),original)
                output.write_bytes(b"native-boundary-test-only")
                return {"path":str(output),"sha256":sha256_file(output),
                        "actual_32bit_float_VFX_passes":True}
            with patch("studio_next.body_cgi.render_original_exr_passes",create=True,side_effect=native) as render:
                result=render_cgi_plan(plan,root,vault.root,root/"passes.zip")
                render.assert_called_once()
                self.assertEqual(result["source_attestations"],
                    [{k:ref[k] for k in ("asset_id","attestation_id")}])
                self.assertEqual(result["sha256"],sha256_file(root/"passes.zip"))
                self.assertTrue(result["actual_32bit_float_VFX_passes"])
                self.assertNotIn("native_controls",result)
            def revoked(*args,**kwargs):
                result=native(*args,**kwargs)
                vault.withdraw_attestation(ref["asset_id"],ref["attestation_id"],reason="Source withdrawn during render")
                return result
            with patch("studio_next.body_cgi.render_original_exr_passes",create=True,side_effect=revoked):
                with self.assertRaises(MediaRightsWithdrawn):
                    render_cgi_plan(plan,root,vault.root,root/"withdrawn.zip")
            self.assertFalse((root/"withdrawn.zip").exists())

    def test_agent_can_query_all_render_material_camera_and_physics_controls(self):
        s=scene()
        self.assertIs(validate_blender_shot(s),s)
        for tool,doc in [('body.cgi_shot',{'scene':s,'assets':[]}),
                         ('body.blender3d',s),('body.exr_passes',s),('body.exr_checkpoint',s)]:
            self.assertTrue(validate_document(tool,doc))
        schema=document_contract('body.cgi_shot')['json_schema']['properties']['scene']
        self.assertIn('physics',schema['properties'])
        self.assertIn('render_settings',schema['properties'])
        self.assertNotIn('default',json.dumps(schema))

    def test_controls_accept_no_shader_code_or_arbitrary_python(self):
        for path in ('material','physics','render','noise','rigid'):
            s=scene()
            target={'material':s['materials'][0], 'physics':s['physics'],
                'render':s['render_settings'],'noise':s['materials'][0]['surface_noise'],
                'rigid':s['objects'][0]['rigid_body']}[path]
            target['python']='__import__("os").system("untrusted")'
            with self.subTest(path=path),self.assertRaises(ValueError):validate_blender_shot(s)
            with self.subTest(schema=path),self.assertRaises(ValueError):validate_document('body.cgi_shot',{'scene':s,'assets':[]})

    def test_numeric_physical_controls_reject_nonfinite_boolean_and_out_of_range(self):
        for key,value in [('seed',True),('seed',-1),('max_bounces',-1),
                          ('adaptive_threshold',float('nan')),('exposure',33)]:
            s=scene();s['render_settings'][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(Invalid3DShot):validate_blender_shot(s)
        for key,value in [('density',float('inf')),('density',-1)]:
            s=scene();s['materials'][1]['volume']['absorption'][key]=value
            with self.assertRaises(Invalid3DShot):validate_blender_shot(s)

    def test_dynamic_animation_parenting_and_missing_world_cannot_hide_conflicting_control(self):
        original=scene()
        cases=[]
        s=copy.deepcopy(original);s.pop('physics');cases.append(s)
        s=copy.deepcopy(original);s['objects'][0]['parent']='floor';cases.append(s)
        s=copy.deepcopy(original);s['objects'][0]['animate']={'location':[{'frame':1,'value':[0,0,1]}]};cases.append(s)
        s=copy.deepcopy(original);s['objects'][0]['rigid_body']['collision_shape']='MESH';cases.append(s)
        s=copy.deepcopy(original);s['objects'][0]['rigid_body']['kinematic']='yes';cases.append(s)
        for s in cases:
            with self.assertRaises(Invalid3DShot):validate_blender_shot(s)
        s=scene();s['objects'][0]['rigid_body']['kinematic']=True
        s['objects'][0]['animate']={'location':[{'frame':1,'value':[0,0,1]},{'frame':12,'value':[1,0,1]}]}
        self.assertIs(validate_blender_shot(s),s)
        s['objects'][0]['animate']['scale']=[{'frame':1,'value':[1,1,1]}]
        with self.assertRaises(Invalid3DShot):validate_blender_shot(s)

    def test_missing_focus_and_competing_distance_animation_are_rejected(self):
        s=scene();s['camera']['depth_of_field']['focus_object']='missing'
        with self.assertRaises(Invalid3DShot):validate_blender_shot(s)
        s=scene();s['camera']['animate_focus_distance']=[{'frame':1,'value':[3]}]
        with self.assertRaises(Invalid3DShot):validate_blender_shot(s)

    def test_no_silently_overwritten_procedural_texture(self):
        for field,noise_field in [('base_color_texture','color_range'),('roughness_texture','roughness_range')]:
            s=scene();m=s['materials'][0];m[field]='map.png'
            if noise_field=='color_range':m['surface_noise'][noise_field]=[[0,0,0,1],[1,1,1,1]]
            with self.assertRaisesRegex(Invalid3DShot,'ignored input'):validate_blender_shot(s)
        s=scene();s['materials'][0]['volume']={}
        with self.assertRaises(Invalid3DShot):validate_blender_shot(s)

    def test_material_and_light_curves_obey_original_clock_and_input_ranges(self):
        s=scene();s['materials'][0]['animate']['coat'][0]['frame']=13
        with self.assertRaises(Invalid3DShot):validate_blender_shot(s)
        s=scene();s['lights'][0]['animate_energy'][0]['value']=[-1]
        with self.assertRaises(Invalid3DShot):validate_blender_shot(s)
        s=scene();s['materials'][0]['animate']['roughness']=[{'frame':1,'value':[.3]}]
        with self.assertRaisesRegex(Invalid3DShot,'overridden'):validate_blender_shot(s)

    def test_physical_shutter_cannot_silently_empty_required_exr_vectors(self):
        s=scene()
        self.assertIs(validate_blender_shot(s),s)
        with self.assertRaisesRegex(Invalid3DShot,'Vector-pass EXR'):
            validate_blender_shot(s,require_vector_passes=True)
        s['render_settings'].pop('motion_blur')
        self.assertIs(validate_blender_shot(s,require_vector_passes=True),s)

    def test_both_exr_entry_points_refuse_blur_before_launch_or_checkpoint(self):
        from studio_next.body_exr_passes import render_original_exr_passes
        from studio_next.body_frame_resume import render_resumable_exr_passes
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/'scene.json';source.write_text(json.dumps(scene()))
            with patch('shutil.which',return_value='/installed/blender'),patch('importlib.util.find_spec',return_value=object()),patch('subprocess.run') as launched:
                for index,render in enumerate((render_original_exr_passes,render_resumable_exr_passes)):
                    with self.assertRaisesRegex(Invalid3DShot,'Vector-pass EXR'):
                        render(source,root,root/f'passes{index}.zip')
                launched.assert_not_called()
            self.assertFalse((root/'.zx7-frame-checkpoints').exists())
            self.assertEqual(list(root.glob('*.zip')),[])


@unittest.skipUnless(shutil.which('blender') and shutil.which('ffmpeg') and shutil.which('ffprobe') and
                     importlib.util.find_spec('numpy') and importlib.util.find_spec('PIL'),
                     'Actual Blender + FFmpeg required for physics/shading/render acceptance')
class NativeCGIControlsAcceptance(unittest.TestCase):
    def test_public_body_real_pixels_physics_frame_resume_and_reuse(self):
        from studio_next.body_cgi_controls_proof import run
        with tempfile.TemporaryDirectory() as temp:
            root=Path(os.environ.get('ZX7_CGI_CONTROLS_PROOF',temp))
            proof=run(root,size=96,samples=4)
            self.assertTrue(proof['all_checks_passed'])
            self.assertTrue(proof['original_clock_subset_physics_identical'])
            self.assertTrue(proof['original_clock_subset_picture_within_quantization_tolerance'])
            self.assertGreater(proof['volume_control_mean_pixel_difference'],.05)
            self.assertGreater(proof['motion_blur_support_gain_pixels'],2)

    def test_real_textured_cgi_derivative_retains_exact_grant_after_graph_reopen(self):
        self._assert_textured_derivative(".mp4")

    @unittest.skipUnless(importlib.util.find_spec("OpenEXR"),"Actual OpenEXR decoder required")
    def test_real_textured_exr_derivative_retains_exact_grant_after_graph_reopen(self):
        self._assert_textured_derivative(".zip")

    @unittest.skipUnless(importlib.util.find_spec("OpenEXR"), "Actual OpenEXR decoder required")
    def test_attested_native_glb_renders_to_verified_exr(self):
        import subprocess
        from studio_next.body_cgi import render_cgi_plan
        from studio_next.body_exr_passes import render_original_exr_passes, verify_exr_bundle
        from studio_next.media_vault import MediaRightsWithdrawn, MediaVault
        from studio_next.test_blender_scene import sample

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            geometry = root / "owner-model.glb"
            subprocess.run([
                "blender", "--background", "--factory-startup", "--python-exit-code", "1",
                "--python-expr", "import bpy; bpy.ops.export_scene.gltf(filepath="
                + repr(str(geometry)) + ", export_format='GLB')",
            ], check=True, capture_output=True, timeout=60)
            vault = MediaVault(root / "vault")
            grant = vault.ingest(geometry, mime="model/gltf-binary", rights="owner_supplied",
                source_type="owner_upload", source_id="native-glb-exr-custody",
                evidence="Original generated mesh for native EXR test", owner_or_generator="owner")
            shot = sample()
            shot.update(width=96, height=64, frames=2, samples=2)
            shot["camera"]["animate_location"][-1]["frame"] = 2
            shot["objects"][1]["animate"]["rotation_degrees"][-1]["frame"] = 2
            mesh = shot["objects"][0]
            mesh.pop("vertices")
            mesh.pop("faces")
            mesh.update(type="licensed_glb", asset=geometry.name, rights="owner_supplied")
            raw = root / "raw.json"
            raw.write_text(json.dumps(shot))
            with self.assertRaisesRegex(ValueError, "verified CAS material rights"):
                render_original_exr_passes(raw, root, root / "raw.zip", assets_root=root)
            source = {key: grant[key] for key in ("asset_id", "attestation_id")}
            plan = root / "plan.json"
            plan.write_text(json.dumps({"scene": shot, "assets": [
                {"name": geometry.name, "media": {"source": geometry.name, **source}}]}))
            bundle = root / "owned.zip"
            result = render_cgi_plan(plan, root, vault.root, bundle)
            self.assertEqual(result["source_attestations"], [source])
            self.assertEqual(verify_exr_bundle(bundle)["original_frame_count"], 2)
            vault.withdraw_attestation(source["asset_id"], source["attestation_id"],
                                       reason="Owner withdrew GLB grant")
            with self.assertRaises(MediaRightsWithdrawn):
                render_cgi_plan(plan, root, vault.root, root / "withdrawn.zip")
            self.assertFalse((root / "withdrawn.zip").exists())

    @staticmethod
    def _textured_scene(root):
        from PIL import Image
        from studio_next.media_vault import MediaVault
        from studio_next.test_blender_scene import sample
        texture = root / "owned-label.png"
        image = Image.new("RGB", (32, 32), (220, 50, 30))
        image.paste((20, 160, 210), (0, 0, 16, 16))
        image.save(texture)
        vault = MediaVault(root / "vault")

        def grant(identity):
            return vault.ingest(texture, mime="image/png", rights="owner_supplied",
                source_type="owner_upload", source_id=identity,
                evidence="Original synthetic authored texture", owner_or_generator="owner")

        original, independent = grant("cgi-exact-grant"), grant("independent-same-bytes")
        scene = sample()
        scene.update(shot_id="owned-textured-cgi", width=96, height=64, frames=2, samples=2)
        scene["camera"]["animate_location"][-1]["frame"] = 2
        scene["objects"][1]["animate"]["rotation_degrees"][-1]["frame"] = 2
        scene["materials"][2]["base_color_texture"] = texture.name
        plan = {"scene": scene, "assets": [{"name": texture.name, "media": {
            "source": texture.name, "asset_id": original["asset_id"],
            "attestation_id": original["attestation_id"]}}]}
        (root / "plan.json").write_text(json.dumps(plan))
        return vault, original, independent, scene

    def _assert_textured_derivative(self, suffix):
        from studio_next.body_integration import run_body_project
        from studio_next.media_vault import MediaRightsWithdrawn, sha256_file
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            vault, original, other, scene = self._textured_scene(root)
            graph={"project":{"creative_intent":"Original texture on a native CGI shot"},
                "assets":[],"shots":[{"id":"shot","purpose":"Owned textured scene",
                                       "duration_seconds":2/scene["fps"]}],
                "tool_graph":[
                    {"id":"shot","tool_id":"body.cgi_shot","purpose":"Render owned native scene",
                     "inputs":{"plan":"plan.json","out":"shot"+suffix},"depends_on":[]},
                    {"id":"custody","tool_id":"body.asset_vault","purpose":"Exact derived rights",
                     "inputs":{"source_witness":{"$node_output":"shot"}},"depends_on":["shot"]}]}
            first=run_body_project(graph,root)
            self.assertEqual(first["status"],"all_tool_results_verified",first)
            if suffix==".zip":
                from studio_next.body_exr_passes import verify_exr_bundle
                self.assertEqual(verify_exr_bundle(root/("shot"+suffix))["original_frame_count"],2)
            digest=sha256_file(root/("shot"+suffix))
            generated=vault.inspect(digest)["rights_attestations"][0]
            self.assertEqual(generated["source_attestations"],[
                {key:original[key] for key in ("asset_id","attestation_id")}])
            derivative=generated["attestation_id"]
            reopened=run_body_project(graph,root)
            self.assertEqual(reopened["reused"],["shot","custody"],reopened)
            vault.withdraw_attestation(original["asset_id"],original["attestation_id"],
                                       reason="Texture grant withdrawn")
            self.assertEqual(vault.inspect(other["asset_id"],attestation_id=other["attestation_id"])
                             ["rights_attestations"][0]["attestation_id"],other["attestation_id"])
            with self.assertRaises(MediaRightsWithdrawn):
                vault.inspect(digest,attestation_id=derivative)
            with self.assertRaises(MediaRightsWithdrawn):
                vault.checkout(digest,derivative,root/("revoked"+suffix))
            self.assertFalse((root/("revoked"+suffix)).exists())
            self.assertNotEqual(run_body_project(graph,root)["status"],"all_tool_results_verified")
            self.assertEqual(sha256_file(root/("shot"+suffix)),digest)

    @unittest.skipUnless(importlib.util.find_spec("OpenEXR") and
                         importlib.util.find_spec("PyOpenColorIO"),
                         "Actual OpenEXR and OCIO decoders required")
    def test_installed_brain_gateway_can_grade_and_retain_rights_from_native_exr(self):
        import asyncio
        import subprocess
        from studio_next.body_aces2_preview import HDR_DISPLAY, HDR_VIEW, SOURCE_COLOR
        from studio_next.body_capability_adapter import connect_installed_zx7_body
        from studio_next.body_exr_passes import verify_exr_bundle
        from studio_next.media_vault import MediaRightsWithdrawn, sha256_file

        async def exercise(root):
            vault, original, independent, _ = self._textured_scene(root)
            gateway = await connect_installed_zx7_body(root)
            revision = gateway._current().revision

            async def invoke(tool, plan, out):
                result = await gateway.invoke("zx7/" + tool, revision=revision,
                                              inputs={"plan": plan, "out": out})
                return json.loads(result["native_result"].content[0].text)

            exr = await invoke("body.cgi_shot", "plan.json", "shot.zip")
            self.assertEqual(verify_exr_bundle(root / "shot.zip")["original_frame_count"], 2)
            grade = {"source": exr["attested_source"], "source_color_space": SOURCE_COLOR,
                     "alpha_association": "associated_scene_linear",
                     "scene_linear_background_rgb": [.025, .045, .09],
                     "display": HDR_DISPLAY, "view": HDR_VIEW}
            (root / "grade.json").write_text(json.dumps(grade))
            movie = await invoke("body.aces2_movie", "grade.json", "master.mov")
            stream = json.loads(subprocess.check_output([
                "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                "-show_streams", "-of", "json", str(root / "master.mov")]))["streams"][0]
            self.assertEqual((stream["codec_name"], stream["pix_fmt"], stream["color_transfer"],
                              stream["color_primaries"], stream["nb_read_frames"]),
                             ("prores", "yuv422p10le", "smpte2084", "bt2020", "2"))
            repeated = await invoke("body.aces2_movie", "grade.json", "master.mov")
            self.assertEqual(repeated["attested_source"], movie["attested_source"])
            vault.withdraw_attestation(original["asset_id"], original["attestation_id"],
                                       reason="Synthetic texture rights withdrawn")
            for artifact in (exr, movie):
                ref = artifact["attested_source"]
                with self.assertRaises(MediaRightsWithdrawn):
                    vault.inspect(ref["asset_id"], attestation_id=ref["attestation_id"])
            vault.inspect(independent["asset_id"], attestation_id=independent["attestation_id"])
            with self.assertRaises(ValueError):
                await invoke("body.aces2_movie", "grade.json", "master.mov")
            self.assertEqual(sha256_file(root / "master.mov"), movie["sha256"])

        with tempfile.TemporaryDirectory() as temp:
            asyncio.run(exercise(Path(temp)))


if __name__=='__main__':unittest.main()
