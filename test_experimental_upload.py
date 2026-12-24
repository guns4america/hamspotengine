# SPDX-License-Identifier: GPL-3.0-or-later
import json,tempfile,unittest
from pathlib import Path
from chirp.drivers import ft4
from chirp import directory
from test_ft65 import FT65Transport
from test_ft65_upload import csv_for
import experimental_upload,universal,write_verification

CLS=ft4.YaesuFT65ERadio
ID=directory.get_driver(CLS)
class Transport(FT65Transport):
    def __init__(self):
        super().__init__(CLS,Path("upstream/tests/images")/(ID+".img"))
        self.approve=True
        self.enabled=False
        self.written=0
        self.review=""
    def confirmWrite(self,review):
        self.review=review
        return self.approve
    def enableExperimentalUpload(self):
        assert self.approve and self.review and not self.enabled
        self.enabled=True
    def disableWrites(self):self.enabled=False
    def writeExperimentalHex(self,hexdata,timeout):
        assert self.enabled
        data=bytes.fromhex(hexdata)
        if data.startswith(b"W"):
            addr=int.from_bytes(data[1:3],"big")
            assert data[3]==16 and data[20]==ft4.checkSum8(data[1:20]) and data[21]==6
            self.raw=self.raw[:addr]+data[4:20]+self.raw[addr+16:]
            self.written+=1
            self.pending=data+b"\x06"
        else:
            super().writeDriverHex(hexdata,timeout)
class ExperimentalTests(unittest.TestCase):
    def test_real_chirp_driver_upload_and_fresh_read(self):
        b=Transport()
        seed=b.radio.get_memory(1).dupe();seed.number=2;b.radio.set_memory(seed);b.raw=b.radio.get_mmap().get_packed()
        original=b.raw
        m=b.radio.get_memory(1);m.name="BETA"
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);write=root/"001";write.mkdir();read=root/"002";read.mkdir()
            self.assertEqual(experimental_upload.write_radio(b,str(write),csv_for(m),ID,CLS.VENDOR,CLS.MODEL,"2"),2)
            self.assertFalse(b.enabled)
            self.assertEqual(b.written,CLS.numblocks-1)
            self.assertEqual(write_verification._raw(write/"original.img"),original)
            self.assertIn("EXPERIMENTAL",b.review)
            self.assertEqual(json.loads((write/"verification.json").read_text())["state"],"pending")
            n=b.written
            universal.read_radio(b,str(read),ID,CLS.VENDOR,CLS.MODEL)
            self.assertEqual(write_verification.compare_pending(CLS.MODEL,str(read)),"verified")
            self.assertEqual(n,b.written)
            radio=CLS(str(read/"original.img"))
            self.assertEqual(radio.get_memory(1).name,"BETA")
            self.assertTrue(radio.get_memory(2).empty)
    def test_cancel_and_wrong_model_do_not_upload(self):
        b=Transport();b.approve=False
        m=b.radio.get_memory(1);m.name="BETA"
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(experimental_upload.write_radio(b,td,csv_for(m),ID,CLS.VENDOR,CLS.MODEL),-1)
            self.assertEqual(b.written,0)
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):experimental_upload.write_radio(b,td,csv_for(m),ID,CLS.VENDOR,"wrong")
            self.assertEqual(b.written,0)
    def test_catalog_has_no_fixture_requirement(self):
        self.assertTrue(any(e["readPreview"] and not e["fixture"] for e in universal.catalog()))
