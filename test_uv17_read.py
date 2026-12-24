import builtins
import csv
import tempfile
import io
from chirp import chirp_common
import unittest
from pathlib import Path
import engine
from chirp.drivers.baofeng_uv17Pro import UV17Pro, _crypt

builtins._ = lambda x: x
FIXTURE = Path("upstream/tests/images/Baofeng_UV-17Pro.img")

class Bridge:
    def __init__(self):
        self.r = UV17Pro(str(FIXTURE))
        self.data = self.r.get_mmap().get_packed()[:UV17Pro.MEM_TOTAL]
        self.pending = b""
        self.frames = []
        self.approve = True
        self.review = None
        self.authorized = None
        self.written = 0
    def report(self, *args):
        pass
    def confirmWrite(self, review):
        self.review = review
        return self.approve
    def enableUV17Write(self, frame):
        assert self.review and self.approve
        self.authorized = frame.split(',')
    def disableWrites(self):
        self.authorized = None
    def resetInput(self):
        self.pending = b""
    def readHex(self, count, timeout):
        data = self.pending[:count]
        self.pending = self.pending[count:]
        return data.hex()
    def writeHex(self, hexdata):
        data = bytes.fromhex(hexdata)
        self.frames.append(data)
        if data == UV17Pro._idents[0]:
            self.pending = b"\x06"
        elif data in dict(UV17Pro._magics):
            self.pending = b"\x06" * dict(UV17Pro._magics)[data]
        elif len(data) == 68 and data[0] == 0x57:
            assert self.authorized and self.authorized.pop(0) == hexdata
            addr = int.from_bytes(data[1:3], "big")
            decoded = _crypt(self.r._encrsym, data[4:])
            self.data = self.data[:addr] + decoded + self.data[addr+64:]
            self.pending = b"\x06"
            self.written += 1
        elif len(data) == 4 and data[0] == 0x52:
            addr = int.from_bytes(data[1:3], "big")
            offset = 0
            for start, n in zip(self.r.MEM_STARTS, self.r.MEM_SIZES):
                if start <= addr < start+n:
                    raw = self.data[offset+addr-start:offset+addr-start+64]
                    self.pending = b"W"+data[1:]+_crypt(self.r._encrsym, raw)
                    return
                offset += n
            raise AssertionError("Unexpected block")
        else:
            raise AssertionError("Unexpected frame")

class UV17ReadTests(unittest.TestCase):
    def test_full_fixture_read(self):
        b = Bridge()
        with tempfile.TemporaryDirectory() as folder:
            count = engine.read_uv17r(b, folder)
            with open(Path(folder,"memories.csv"), newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            expected = [b.r.get_memory(n).to_csv() for n in range(1,1001) if not b.r.get_memory(n).empty]
            self.assertEqual(count,len(expected))
            self.assertEqual([list(r.values()) for r in rows],expected)
            self.assertTrue(Path(folder,"original.img").is_file())
            self.assertEqual(len([f for f in b.frames if len(f)==4 and f[0]==0x52]),UV17Pro.MEM_TOTAL//64)
    def csv_for(self, *mems):
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(chirp_common.Memory.CSV_FORMAT)
        for mem in mems:
            writer.writerow(mem.to_csv())
        return out.getvalue()

    def test_single_name_write_preserves_other_bytes(self):
        b = Bridge()
        n = next(n for n in range(1,1001) if not b.r.get_memory(n).empty)
        m = b.r.get_memory(n)
        original = bytes(b.data)
        m.name = "Test17"
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(engine.write_uv17r(b, folder, self.csv_for(m)), 1)
            self.assertTrue(Path(folder,"original.img").is_file())
            self.assertIn("Test17", b.review)
            self.assertEqual(b.written,1)
            self.assertIsNone(b.authorized)
            edited = UV17Pro(str(Path(folder,"prepared.img")))
            self.assertEqual(edited.get_memory(n).name,"Test17")
            self.assertEqual(bytes(b.data), edited.get_mmap().get_packed())
            self.assertTrue(all(a==z for i,(a,z) in enumerate(zip(original,b.data)) if i not in range((n-1)*32+20,n*32)))

    def test_name_write_cancel_and_invalid_frequency_rejected(self):
        b = Bridge()
        n = next(n for n in range(1,1001) if not b.r.get_memory(n).empty)
        m = b.r.get_memory(n)
        m.name = "Test17"
        b.approve = False
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(engine.write_uv17r(b, folder, self.csv_for(m)), -1)
            self.assertEqual(b.written,0)
        m.freq = 9999999999
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                engine.write_uv17r(b, folder, self.csv_for(m))
        self.assertEqual(b.written,0)

    def test_multiple_changes_add_delete_preserve_unlisted(self):
        b = Bridge()
        first = b.r.get_memory(2)
        first.name = "First"
        second = b.r.get_memory(3)
        second.name = "Second"
        new = b.r.get_memory(4).dupe()
        new.number = 1
        new.name = "New"
        original = bytes(b.data)
        with tempfile.TemporaryDirectory() as folder:
            count = engine.write_uv17r(b,folder,self.csv_for(first,second,new),"4")
            self.assertEqual(count,4)
            self.assertEqual(b.written,2)
            self.assertIn("Memory 4",b.review)
            self.assertIn("Empty slot",b.review)
            staged=UV17Pro(str(Path(folder,"prepared.img")))
            self.assertEqual(staged.get_memory(1).name,"New")
            self.assertEqual(staged.get_memory(2).name,"First")
            self.assertEqual(staged.get_memory(3).name,"Second")
            self.assertTrue(staged.get_memory(4).empty)
            self.assertEqual(original[128:],b.data[128:])
            self.assertIn('"pending"',Path(folder,"verification.json").read_text())
            frames_before=len(b.frames)
            written_before=b.written
            with tempfile.TemporaryDirectory() as read:
                engine.read_uv17r(b,read)
                self.assertEqual(engine.write_verification.compare_images("UV-17R",engine.write_verification._raw(Path(folder,"prepared.img")),engine.write_verification._raw(Path(read,"original.img")))["state"],"verified")
            self.assertGreater(len(b.frames),frames_before)
            self.assertEqual(b.written,written_before)

    def test_frequency_tone_update(self):
        b=Bridge()
        mem=b.r.get_memory(2)
        mem.freq=146940000
        mem.duplex="-"
        mem.offset=600000
        mem.tmode="Tone"
        mem.rtone=100.0
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(engine.write_uv17r(b,folder,self.csv_for(mem)),1)
            staged=UV17Pro(str(Path(folder,"prepared.img")))
            self.assertEqual(engine._memory_signature(staged.get_memory(2)),engine._memory_signature(mem))

    def test_overlapping_deletion_rejected(self):
        b=Bridge()
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                engine.write_uv17r(b,folder,self.csv_for(b.r.get_memory(2)),"2")
        self.assertEqual(b.written,0)

    def test_readback_mismatch(self):
        class MismatchBridge(Bridge):
            def writeHex(self,hexdata):
                super().writeHex(hexdata)
                if self.written and hexdata=="52000040":
                    self.pending=self.pending[:4]+bytes([self.pending[4]^1])+self.pending[5:]
        b=MismatchBridge()
        m=b.r.get_memory(2)
        m.name="Changed"
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(engine.write_uv17r(b,folder,self.csv_for(m)),1)
            self.assertIn('"pending"',Path(folder,"verification.json").read_text())
            frames_before=len(b.frames)
            written_before=b.written
            with tempfile.TemporaryDirectory() as read:
                engine.read_uv17r(b,read)
                self.assertEqual(engine.write_verification.compare_images("UV-17R",engine.write_verification._raw(Path(folder,"prepared.img")),engine.write_verification._raw(Path(read,"original.img")))["state"],"mismatch")
            self.assertGreater(len(b.frames),frames_before)
            self.assertEqual(b.written,written_before)

    def test_corrupt_read_headers_block_export_and_write(self):
        for header in (bytes.fromhex("12000000"), bytes.fromhex("57004040"), bytes.fromhex("57000020")):
            class BadBridge(Bridge):
                def writeHex(self, hexdata):
                    super().writeHex(hexdata)
                    if len(bytes.fromhex(hexdata)) == 4 and hexdata.startswith("52"):
                        self.pending = header + self.pending[4:]
            for writing in (False, True):
                b = BadBridge()
                with tempfile.TemporaryDirectory() as folder:
                    with self.assertRaisesRegex(RuntimeError,"Corrupted UV-17R read"):
                        if writing:
                            engine.write_uv17r(b, folder, "")
                        else:
                            engine.read_uv17r(b, folder)
                    self.assertFalse(Path(folder,"original.img").exists())
                    self.assertFalse(Path(folder,"memories.csv").exists())
                    self.assertEqual(b.written,0)
                    self.assertIsNone(b.review)

    def test_changed_target_block_prevents_upload(self):
        class ChangedBridge(Bridge):
            def writeHex(self, hexdata):
                super().writeHex(hexdata)
                if self.review and len(bytes.fromhex(hexdata)) == 4 and hexdata.startswith("52"):
                    self.pending = self.pending[:4] + bytes([self.pending[4] ^ 1]) + self.pending[5:]
        b = ChangedBridge()
        n = next(n for n in range(1,1001) if not b.r.get_memory(n).empty)
        m = b.r.get_memory(n)
        m.name = "Test17"
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(RuntimeError,"target block changed"):
                engine.write_uv17r(b, folder, self.csv_for(m))
        self.assertEqual(b.written,0)
        self.assertIsNone(b.authorized)

    def test_invalid_decoded_memory_is_not_published(self):
        from unittest.mock import patch
        b = Bridge()
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(UV17Pro,"get_memory",side_effect=ValueError("bad tone")):
                with self.assertRaisesRegex(ValueError,"could not decode memory 1"):
                    engine.write_uv17r(b, folder, "")
            self.assertTrue(Path(folder,"unverified.img").exists())
            self.assertFalse(Path(folder,"original.img").exists())
            self.assertFalse(Path(folder,"memories.csv").exists())
            self.assertEqual(b.written,0)

    def test_blocks_write_frames_and_unrecognized_magic(self):
        b = Bridge()
        p = engine.UV17ReadSerial(b)
        for frame in [b"W\x00\x00\x40"+bytes(64), b"R\x80\x40\x40", b"R\x00\x00\x20", b"BAD"]:
            with self.assertRaises(RuntimeError):
                p.write(frame)
        self.assertEqual(b.frames,[])

if __name__ == "__main__":
    unittest.main()
