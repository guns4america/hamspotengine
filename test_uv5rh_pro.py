# SPDX-License-Identifier: GPL-3.0-or-later
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import experimental_upload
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
        data = bytes.fromhex(hexdata)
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
            self.pending = encode(b"W"+plain[1:]+b"\xff"*driver.BLK_SZ)
        else:
            raise AssertionError("Unexpected frame in read: "+plain.hex())
    def writeExperimentalHex(self,*args):
        raise AssertionError("Upload must be blocked")

class ProTests(unittest.TestCase):
    def test_catalog_and_write_gate(self):
        entry=universal.selected_entry(ID,"Baofeng",MODEL)
        self.assertTrue(entry["readOnly"])
        self.assertEqual(entry["bounds"],[1,640])
        self.assertIs(universal.driver_for(entry),driver.BF5RHPro)
        with self.assertRaisesRegex(ValueError,"read-only"):
            experimental_upload.write_radio(Bridge(),None,None,ID,"Baofeng",MODEL)
        with self.assertRaisesRegex(Exception,"read-only"):
            driver.BF5RHPro(None).sync_out()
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
