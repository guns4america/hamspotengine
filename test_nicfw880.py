# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic fixtures for the native nicFW read-only protocol."""
import struct
import tempfile
import unittest
from pathlib import Path

import nicfw880 as n
import universal

class Bridge:
    def __init__(self, failure=False):
        self.pending=bytearray()
        self.data=bytearray([255])*(n.END-n.START)
        self.failure=failure
        self.frames=[]
        self.baud=[]
        offset=4*n.RECORD
        struct.pack_into("<II",self.data,offset,44430000,44930000)
        struct.pack_into("<HH",self.data,offset+12,1148,1148)
        self.data[offset+18:offset+23]=b"\0\0\0\6\0"
        self.data[offset+32:offset+62]=b"Test70".ljust(30,b" ")
    def configureSerial(self,baud,*args): self.baud.append(baud)
    def hasHardwareControlLines(self): return True
    def setDtr(self,*args): pass
    def setRts(self,*args): pass
    def resetInput(self): self.pending.clear()
    def writeDriverHex(self,h,*args):
        b=bytes.fromhex(h)
        self.frames.append(b)
        if b==n.HELLO:
            self.pending.extend(n.ACK*2)
            return
        assert len(b)==7 and b[:2]==b"\xaa\x30" and b[-1]==0
        i=struct.unpack_from("<I",b,2)[0]-n.START
        frame=b[:6]+self.data[i:i+n.BLOCK]
        self.pending.extend(frame+bytes([(sum(frame[2:])+self.failure)&255]))
    def readHex(self,size,*args):
        out=self.pending[:size]
        del self.pending[:size]
        return out.hex()
    def report(self,*args): pass

class NicFWTest(unittest.TestCase):
    def run_read(self,b,folder):
        return universal.read_radio(b,folder,"iRadio_UV-98_nicFW880","iRadio","UV-98 (nicFW880)")
    def test_read_only_capture(self):
        b=Bridge()
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(self.run_read(b,folder),1)
            self.assertEqual(len(b.frames),489)
            self.assertEqual(b.baud[-1],n.BAUD)
            self.assertIn("Test70,444.300000,+,5.000000,TSQL,114.8,114.8",Path(folder,"memories.csv").read_text())
            self.assertTrue(Path(folder,"original.img").exists())
    def test_corrupt_packet(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(Exception,"checksum"):
                self.run_read(Bridge(True),folder)
            self.assertFalse(Path(folder,"original.img").exists())
    def test_write_disabled(self):
        with self.assertRaisesRegex(Exception,"not supported"):
            n.NicFW880(None).sync_out()
        self.assertTrue(universal.selected_entry("iRadio_UV-98_nicFW880","iRadio","UV-98 (nicFW880)")["readOnly"])

if __name__=="__main__": unittest.main()
