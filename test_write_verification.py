# SPDX-License-Identifier: GPL-3.0-or-later
import json,tempfile,unittest
from pathlib import Path
import write_verification as verify

class VerificationTests(unittest.TestCase):
    def test_full_and_channel_only_match(self):
        expected=bytes(0x1948)
        self.assertEqual(verify.compare_images("UV-5R",expected,expected)["state"],"verified")
        actual=bytearray(expected);actual[0x808]=1
        report=verify.compare_images("UV-5R",expected,bytes(actual))
        self.assertEqual(report["state"],"channels_verified")
        self.assertEqual(report["differentBytes"],1)
        actual[0x1008]=1
        self.assertEqual(verify.compare_images("UV-5R",expected,bytes(actual))["state"],"mismatch")
    def test_identity_or_channel_difference_is_mismatch(self):
        expected=bytes(0x1948)
        for i in (0,8,0x807,0x1807):
            actual=bytearray(expected);actual[i]=1
            self.assertEqual(verify.compare_images("UV-5R",expected,bytes(actual))["state"],"mismatch")
        self.assertEqual(verify.compare_images("UV-5R",expected,expected[:-1])["state"],"mismatch")
    def test_uv17_requires_full_match(self):
        expected=bytes(0x8380)
        actual=bytearray(expected);actual[-1]=1
        self.assertEqual(verify.compare_images("UV-17R",expected,bytes(actual))["state"],"mismatch")
    def test_followup_is_read_only_and_records_success(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);write=root/"001";write.mkdir();read=root/"002";read.mkdir()
            raw=bytes(0x8380)
            (write/"prepared.img").write_bytes(raw)
            verify.save_report(write/"verification.json",{"state":"pending"})
            (read/"original.img").write_bytes(raw)
            self.assertEqual(verify.compare_pending("UV-17R",str(read)),"verified")
            self.assertEqual(json.loads((write/"verification.json").read_text())["state"],"pending")
            self.assertEqual(json.loads((write/"followup_verification.json").read_text())["state"],"verified")
            self.assertEqual((write/"prepared.img").read_bytes(),raw)
            self.assertEqual(verify.compare_pending("UV-17R",str(read)),"")
    def test_newer_unacknowledged_prepared_image_supersedes_pending(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for name in ("001","002","003"):(root/name).mkdir()
            raw=bytes(0x8380)
            for name in ("001","002"):(root/name/"prepared.img").write_bytes(raw)
            verify.save_report(root/"001"/"verification.json",{"state":"pending"})
            (root/"003"/"original.img").write_bytes(raw)
            self.assertEqual(verify.compare_pending("UV-17R",str(root/"003")),"")
    def test_mismatch_does_not_resolve_pending(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);write=root/"001";write.mkdir();read=root/"002";read.mkdir()
            (write/"prepared.img").write_bytes(bytes(0x8380));(read/"original.img").write_bytes(bytes([1])*0x8380)
            verify.save_report(write/"verification.json",{"state":"pending"})
            self.assertEqual(verify.compare_pending("UV-17R",str(read)),"mismatch")
            self.assertFalse((write/"followup_verification.json").exists())

    def test_baofeng_ble_journal_requires_same_adapter_and_confirmation(self):
        for model,size in (("UV-5R",0x1948),("UV-17R",0x8380)):
            with self.subTest(model=model), tempfile.TemporaryDirectory() as td:
                root=Path(td);write=root/"001";write.mkdir();read=root/"002";read.mkdir()
                expected=bytes(size)
                (write/"original.img").write_bytes(bytes([1])*size)
                (write/"prepared.img").write_bytes(expected)
                (read/"original.img").write_bytes(expected)
                verify.begin_ble_upload(write,"a"*64,1,model)
                self.assertEqual(json.loads(verify.pending_ble_info(root))["state"],"in_progress")
                with self.assertRaises(ValueError):
                    verify.begin_ble_upload(read,"a"*64,1,model)
                verify.mark_ble_acknowledged(write)
                self.assertEqual(verify.verify_ble_pending(root,read,"b"*64,False,model,True),"different_device")
                self.assertEqual(verify.verify_ble_pending(root,read,"a"*64,False,model,False),"confirmation_required")
                self.assertEqual(verify.verify_ble_pending(root,read,"a"*64,False,model,True),"verified")
                self.assertEqual(verify.pending_ble_info(root),"{}")

    def test_baofeng_ble_interrupted_and_channel_only_verification(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);write=root/"001";write.mkdir();read=root/"002";read.mkdir()
            expected=bytes(0x1948)
            (write/"original.img").write_bytes(expected)
            (write/"prepared.img").write_bytes(expected)
            actual=bytearray(expected);actual[0x808]=1
            (read/"original.img").write_bytes(actual)
            verify.begin_ble_upload(write,"a"*64,1,"UV-5R")
            self.assertEqual(verify.verify_ble_pending(root,read,"",True,"UV-5R"),"channels_verified")
            self.assertEqual(verify.pending_ble_info(root),"{}")
