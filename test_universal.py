# SPDX-License-Identifier: GPL-3.0-or-later
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import universal
from chirp import chirp_common
from chirp.drivers.baofeng_uv17Pro import UV17Pro
from test_uv17_read import Bridge

class Transport(Bridge):
    def __init__(self):
        super().__init__()
        self.settings=[]
        self.lines=[]
    def configureSerial(self,*args): self.settings.append(args)
    def setDtr(self,v): self.lines.append(("DTR",v))
    def setRts(self,v): self.lines.append(("RTS",v))
    def writeDriverHex(self,hexdata,timeout): self.writeHex(hexdata)
    def availableBytes(self): return len(self.pending)
    def resetOutput(self): pass

class UniversalTests(unittest.TestCase):
    def setUp(self):
        self.entry=next(e for e in universal.catalog() if e["readPreview"] and e["module"]=="chirp.drivers.baofeng_uv17Pro" and e["model"]=="UV-17Pro")
    def test_catalog_authentication_and_real_driver(self):
        e=self.entry
        self.assertIs(universal.driver_for(universal.selected_entry(e["id"],e["vendor"],e["model"])),UV17Pro)
        with self.assertRaises(ValueError): universal.selected_entry(e["id"],e["vendor"],"different model")
        with self.assertRaises(ValueError): universal.selected_entry("unknown",e["vendor"],e["model"])
        self.assertEqual(json.loads(universal.driver_info(e["id"],e["vendor"],e["model"]))["baud"],115200)
    def test_driver_parameters(self):
        b=Transport()
        pipe=universal.SerialPipe(b,UV17Pro)
        self.assertEqual(b.settings[-1],(115200,8,1.0,"N"))
        pipe.baudrate=19200
        pipe.parity="E"
        pipe.stopbits=2
        self.assertEqual(b.settings[-1],(19200,8,2.0,"E"))
        pipe.rts=False
        self.assertEqual(b.lines[-1],("RTS",False))
        with self.assertRaises(ValueError): pipe.rtscts=True
    def test_real_driver_download_with_fixture(self):
        e=self.entry
        b=Transport()
        with tempfile.TemporaryDirectory() as folder:
            n=universal.read_radio(b,folder,e["id"],e["vendor"],e["model"])
            self.assertEqual(n,len(list(universal.memory_rows(b.r))))
            self.assertTrue(Path(folder,"original.img").is_file())
            self.assertTrue(Path(folder,"memories.csv").is_file())
            self.assertEqual(b.written,0)
    def test_generic_uv17_corrupted_block_rejected(self):
        class BadTransport(Transport):
            def writeHex(self,hexdata):
                super().writeHex(hexdata)
                if len(hexdata)==8 and hexdata.startswith("52"):
                    self.pending=bytes.fromhex("12000000")+self.pending[4:]
        e=self.entry
        b=BadTransport()
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(Exception):
                universal.read_radio(b,folder,e["id"],e["vendor"],e["model"])
            self.assertFalse(Path(folder,"original.img").exists())
            self.assertEqual(b.written,0)
    def test_wrong_detected_class_fails_before_read(self):
        e=self.entry
        b=Transport()
        with tempfile.TemporaryDirectory() as folder, patch.object(UV17Pro,"detect_from_serial",return_value=object):
            with self.assertRaisesRegex(ValueError,"different model"):
                universal.read_radio(b,folder,e["id"],e["vendor"],e["model"])
            self.assertFalse(Path(folder,"original.img").exists())
            self.assertEqual(b.written,0)