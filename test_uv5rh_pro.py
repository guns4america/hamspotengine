# SPDX-License-Identifier: GPL-3.0-or-later
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import experimental_upload
import csv
import io
import write_verification
from chirp import chirp_common
import universal
from chirp.drivers import baofeng_bf5rhpro as driver

ID = "Baofeng_UV-5RH_Pro"
MODEL = "UV-5RH Pro"

class Bridge:
    def __init__(self, fallback=False, identity=b"BF-5RH"):
        self.fallback = fallback
        self.identity = identity
        self.pending = b""
        self.seed = None
        self.baud = []
        self.blocks = []
        self.raw = bytearray(b"\xff" * driver.IMAGE_SZ)
        self.approve = True
        self.enabled = False
        self.written = []
        self.review = ""
    def configureSerial(self, baud, *args):
        self.baud.append(baud)
    def setDtr(self, value): pass
    def setRts(self, value): pass
    def resetInput(self): self.pending = b""
    def resetOutput(self): pass
    def report(self, *args): pass
    def readHex(self, size, timeout):
        data, self.pending = self.pending[:size], self.pending[size:]
        return data.hex()
    def writeDriverHex(self, hexdata, timeout):
        self._frame(bytes.fromhex(hexdata), False, timeout)
    def _frame(self, data, upload, timeout):
        if data == driver.T_INFO:
            self.pending = b"" if self.fallback else b"A" + bytes(15)
            return
        if data.startswith(b"PROGRAM"):
            self.seed = data[-1]
            self.pending = bytes([0x41 ^ self.seed])
            return
        plain = bytes(x ^ self.seed for x in data)
        def encode(value): return bytes(x ^ self.seed for x in value)
        if plain == b"INFORMATION":
            self.pending = encode(self.identity.ljust(16,b"\0"))
        elif plain == driver.DEFAULT_PWD or plain in (b"R",b"END\0"):
            self.pending = encode(b"A")
        elif len(plain)==4 and plain[0]==0x52:
            address=int.from_bytes(plain[1:],"big")
            assert address in driver.ADDRS
            self.blocks.append(address)
            start=driver.ADDRS.index(address)*driver.BLK_SZ
            self.pending = encode(b"W"+plain[1:]+self.raw[start:start+driver.BLK_SZ])
        elif upload and len(plain)==4+driver.BLK_SZ and plain[0]==0x57:
            address=int.from_bytes(plain[1:4],"big")
            assert address in driver.ADDRS and timeout>=5000
            start=driver.ADDRS.index(address)*driver.BLK_SZ
            self.raw[start:start+driver.BLK_SZ]=plain[4:]
            self.written.append(address)
            self.pending=encode(b"A")
        else:
            raise AssertionError("Unexpected frame in read: "+plain.hex())
    def confirmWrite(self, review):
        self.review=review
        return self.approve
    def enableExperimentalUpload(self):
        assert self.approve and self.review and not self.enabled
        self.enabled=True
    def disableWrites(self): self.enabled=False
    def writeExperimentalHex(self, hexdata, timeout):
        assert self.enabled
        self._frame(bytes.fromhex(hexdata), True, timeout)

def project():
    m=chirp_common.Memory(number=640)
    m.name="TEST"
    m.freq=146520000
    m.mode="FM"
    m.power=driver.BF5RHPro.POWER_LEVELS[0]
    out=io.StringIO()
    writer=csv.writer(out)
    writer.writerow(chirp_common.Memory.CSV_FORMAT)
    writer.writerow(m.to_csv())
    return out.getvalue()

class ProTests(unittest.TestCase):
    def test_catalog(self):
        entry=universal.selected_entry(ID,"Baofeng",MODEL)
        self.assertFalse(entry["readOnly"])
        self.assertEqual(entry["minimumEngineVersion"],22)
        self.assertEqual(entry["bounds"],[1,640])
        self.assertIs(universal.driver_for(entry),driver.BF5RHPro)
    @patch.object(driver.time,"sleep")
    def test_experimental_upload_and_readback(self,sleep):
        for fallback in (False,True):
            with self.subTest(fallback=fallback), tempfile.TemporaryDirectory() as folder:
                bridge=Bridge(fallback)
                original=bytes(bridge.raw)
                write=Path(folder,"001");write.mkdir()
                read=Path(folder,"002");read.mkdir()
                self.assertEqual(experimental_upload.write_radio(bridge,str(write),project(),ID,"Baofeng",MODEL),1)
                self.assertIn("EXPERIMENTAL",bridge.review)
                self.assertFalse(bridge.enabled)
                self.assertEqual(bridge.written,driver.ADDRS)
                self.assertEqual(write_verification._raw(write/"original.img"),original)
                self.assertEqual(write_verification._raw(write/"prepared.img"),bytes(bridge.raw))
                self.assertNotEqual(write_verification._raw(write/"review"/"prepared.img"),bytes(bridge.raw))
                self.assertEqual(universal.read_radio(bridge,str(read),ID,"Baofeng",MODEL),1)
                self.assertEqual(write_verification.compare_pending(MODEL,str(read)),"verified")
                radio=driver.BF5RHPro(str(read/"original.img"))
                self.assertEqual(radio.get_memory(640).name,"TEST")
                self.assertEqual(int(radio._memobj.zone_hdr.zone_cnt),1)
    @patch.object(driver.time,"sleep")
    def test_cancel_or_wrong_identity_prevents_upload(self,sleep):
        for identity in (b"BF-5RH",b"BF-K6"):
            with self.subTest(identity=identity), tempfile.TemporaryDirectory() as folder:
                bridge=Bridge(identity=identity)
                bridge.approve=False
                if identity == b"BF-5RH":
                    self.assertEqual(experimental_upload.write_radio(bridge,folder,project(),ID,"Baofeng",MODEL),-1)
                    self.assertTrue(Path(folder,"original.img").is_file())
                else:
                    with self.assertRaisesRegex(Exception,"Radio Mismatch"):
                        experimental_upload.write_radio(bridge,folder,project(),ID,"Baofeng",MODEL)
                self.assertEqual(bridge.written,[])
                self.assertFalse(bridge.enabled)
    @patch.object(driver.time,"sleep")
    def test_read_and_baud_fallback(self, sleep):
        for fallback in (False,True):
            with self.subTest(fallback=fallback), tempfile.TemporaryDirectory() as folder:
                bridge=Bridge(fallback)
                self.assertEqual(universal.read_radio(bridge,folder,ID,"Baofeng",MODEL),0)
                self.assertEqual(bridge.blocks,driver.ADDRS)
                self.assertIn(115200 if fallback else 19200,bridge.baud)
                self.assertTrue(Path(folder,"original.img").is_file())
                self.assertTrue(Path(folder,"memories.csv").is_file())
    @patch.object(driver.time,"sleep")
    def test_wrong_identity_rejected(self,sleep):
        with tempfile.TemporaryDirectory() as folder:
            bridge=Bridge(identity=b"BF-K6")
            with self.assertRaisesRegex(Exception,"Radio Mismatch"):
                universal.read_radio(bridge,folder,ID,"Baofeng",MODEL)
            self.assertEqual(bridge.blocks,[])
            self.assertFalse(Path(folder,"original.img").exists())
if __name__=="__main__":
    unittest.main()
