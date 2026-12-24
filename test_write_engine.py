import builtins
import csv
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import engine
from chirp import chirp_common

builtins._ = lambda x: x
FIXTURE = Path("upstream/tests/images/Baofeng_UV-5R.img")
Driver = engine.BaofengUV5R

class Bridge:
    def __init__(self):
        self.enabled = False
        self.uploaded = False
        self.directory = None
        self.approve = True
        self.downloads = 0
        self.review = None
    def report(self, *args):
        pass
    def confirmWrite(self, review):
        assert not self.enabled
        assert os.path.exists(os.path.join(self.directory, "original.img"))
        self.review = review
        return self.approve
    def enableWrites(self, raw):
        assert raw
        assert self.review and self.approve
        assert os.path.exists(os.path.join(self.directory, "original.img"))
        self.enabled = True
    def disableWrites(self):
        self.enabled = False
    def resetInput(self):
        pass
    def writeHex(self, data):
        assert self.enabled

class FixtureRadio(Driver):
    def sync_in(self):
        self.pipe.bridge.downloads += 1
        self.load_mmap(str(Path(self.pipe.bridge.directory, 'prepared.img') if self.pipe.bridge.uploaded else FIXTURE))
    def sync_out(self):
        assert self.pipe.writable
        self.pipe.bridge.uploaded = True

def csv_for(*memories):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(chirp_common.Memory.CSV_FORMAT)
    for m in memories:
        writer.writerow(m.to_csv())
    return out.getvalue()

class WriteTests(unittest.TestCase):
    def setUp(self):
        self.radio = Driver(str(FIXTURE))
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bridge = Bridge()
        self.bridge.directory = self.temp.name

    def run_write(self, text, deletes=""):
        with patch.object(engine, "BaofengUV5R", FixtureRadio):
            return engine.write_uv5r(self.bridge, self.temp.name, text, deletes)

    def test_changed_channel(self):
        m = self.radio.get_memory(0)
        m.name = "TEST"
        self.assertEqual(self.run_write(csv_for(m)), 1)
        self.assertTrue(self.bridge.uploaded)
        self.assertFalse(self.bridge.enabled)
        original = Path(self.temp.name, "original.img").read_bytes()
        edited = Driver(str(Path(self.temp.name, "prepared.img")))
        self.assertEqual(edited.get_memory(0).name, "TEST")
        self.assertEqual(edited.get_memory(1).to_csv(), self.radio.get_memory(1).to_csv())
        self.assertEqual(original, self.radio.get_mmap().get_packed())

    def test_lowercase_name_normalized_and_reviewed(self):
        m = self.radio.get_memory(0)
        m.name = "Test"
        self.assertEqual(self.run_write(csv_for(m)), 1)
        self.assertIn("TEST", self.bridge.review)
        self.assertEqual(Driver(str(Path(self.temp.name, "prepared.img"))).get_memory(0).name, "TEST")

    def test_review_cancel_no_upload(self):
        m = self.radio.get_memory(0)
        m.name = "TEST"
        self.bridge.approve = False
        self.assertEqual(self.run_write(csv_for(m)), -1)
        self.assertIn("Memory 0", self.bridge.review)
        self.assertIn("TEST", self.bridge.review)
        self.assertFalse(self.bridge.uploaded)
        self.assertFalse(self.bridge.enabled)

    def test_multiple_changes_verified(self):
        m = self.radio.get_memory(0)
        n = self.radio.get_memory(1)
        m.name = "ONE"
        n.name = "TWO"
        self.assertEqual(self.run_write(csv_for(m,n)),2)
        self.assertTrue(self.bridge.uploaded)
        self.assertIn("Memory 0", self.bridge.review)
        self.assertIn("Memory 1", self.bridge.review)
        self.assertIn('"pending"', Path(self.temp.name,"verification.json").read_text())
        self.assertEqual(self.bridge.downloads,1)
        with tempfile.TemporaryDirectory() as read:
            with patch.object(engine,"BaofengUV5R",FixtureRadio):
                engine.read_uv5r(self.bridge,read)
            self.assertEqual(engine.write_verification.compare_images("UV-5R",engine.write_verification._raw(Path(self.temp.name,"prepared.img")),engine.write_verification._raw(Path(read,"original.img")))["state"],"verified")
        self.assertEqual(self.bridge.downloads,2)
        staged=Driver(str(Path(self.temp.name,"prepared.img")))
        self.assertEqual(staged.get_memory(0).name,"ONE")
        self.assertEqual(staged.get_memory(1).name,"TWO")
        self.assertEqual(staged.get_memory(2).to_csv(),self.radio.get_memory(2).to_csv())

    def test_explicit_delete(self):
        self.assertFalse(self.radio.get_memory(0).empty)
        self.assertEqual(self.run_write(csv_for(),"0"),1)
        self.assertTrue(Driver(str(Path(self.temp.name,"prepared.img"))).get_memory(0).empty)
        self.assertIn("Empty slot",self.bridge.review)

    def test_add_new_memory(self):
        n=next(n for n in range(128) if self.radio.get_memory(n).empty)
        m=self.radio.get_memory(0).dupe()
        m.number=n
        m.name="NEW"
        self.assertEqual(self.run_write(csv_for(m)),1)
        staged=Driver(str(Path(self.temp.name,"prepared.img")))
        self.assertFalse(staged.get_memory(n).empty)
        self.assertEqual(staged.get_memory(n).name,"NEW")

    def test_readback_mismatch_flagged(self):
        m=self.radio.get_memory(0)
        m.name="TEST"
        with patch.object(FixtureRadio,"sync_in",lambda r:r.load_mmap(str(FIXTURE))):
            self.assertEqual(self.run_write(csv_for(m)),1)
        self.assertIn('"pending"',Path(self.temp.name,"verification.json").read_text())
        with tempfile.TemporaryDirectory() as read:
            with patch.object(engine,"BaofengUV5R",FixtureRadio), patch.object(FixtureRadio,"sync_in",lambda r:r.load_mmap(str(FIXTURE))):
                engine.read_uv5r(self.bridge,read)
            self.assertEqual(engine.write_verification.compare_images("UV-5R",engine.write_verification._raw(Path(self.temp.name,"prepared.img")),engine.write_verification._raw(Path(read,"original.img")))["state"],"mismatch")

    def test_conflicting_delete_rejected(self):
        with self.assertRaisesRegex(ValueError,"edited and deleted"):
            self.run_write(csv_for(self.radio.get_memory(0)),"0")
        self.assertFalse(self.bridge.uploaded)

    def test_duplicate_and_out_of_range_deletes(self):
        for deletes in ("0,0","128"):
            with self.assertRaises(ValueError):
                self.run_write(csv_for(),deletes)
            self.assertFalse(self.bridge.uploaded)

    def test_unchanged_no_upload(self):
        self.assertEqual(self.run_write(csv_for(self.radio.get_memory(0))), 0)
        self.assertFalse(self.bridge.uploaded)
        self.assertFalse(self.bridge.enabled)

    def test_invalid_no_upload(self):
        m = self.radio.get_memory(0)
        m.name = "TOOLONGNAME"
        with self.assertRaises(ValueError):
            self.run_write(csv_for(m))
        self.assertFalse(self.bridge.uploaded)
        self.assertFalse(self.bridge.enabled)

    def test_duplicate_no_upload(self):
        m = self.radio.get_memory(0)
        with self.assertRaises(ValueError):
            self.run_write(csv_for(m, m))
        self.assertFalse(self.bridge.uploaded)

    def test_write_frame_gate(self):
        packet = b"X\x00\x00\x10" + b"\x00" * 16
        with self.assertRaises(RuntimeError):
            engine.AndroidSerial(self.bridge).write(packet)
        self.bridge.enabled = True
        pipe = engine.AndroidSerial(self.bridge, writable=True)
        self.assertEqual(pipe.write(packet), 20)
        with self.assertRaises(RuntimeError):
            pipe.write(packet[:-1])

if __name__ == "__main__":
    unittest.main()
