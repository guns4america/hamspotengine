# SPDX-License-Identifier: GPL-3.0-or-later
import unittest,tempfile,csv,io,json
from pathlib import Path
from chirp.drivers import tdh8
from chirp import chirp_common, errors
from test_tdh8 import TDTransport,ROOT
import universal,tdh8_upload

class UploadTransport(TDTransport):
    def __init__(self,approve=True):
        super().__init__(tdh8.TDH8,Path("upstream/tests/images")/(ROOT+".img"))
        self.approve=approve
        self.enabled=False
        self.blocks=0
    def confirmWrite(self,review):
        assert self.blocks==0
        return self.approve
    def enableDriverUpload(self,raw):
        assert self.approve
        self.enabled=True
        self.expected=bytes.fromhex(raw)
    def disableWrites(self):self.enabled=False
    def writeDriverHex(self,hexdata,timeout):
        data=bytes.fromhex(hexdata)
        if data.startswith(b"W"):
            assert self.enabled
            addr=int.from_bytes(data[1:3],"big")
            assert addr==self.blocks*32
            block=data[4:36]
            assert block==self.expected[addr+8:addr+40]
            assert data[-1]==sum(block)&255
            self.raw=self.raw[:addr+8]+block+self.raw[addr+40:]
            self.blocks+=1
            self.pending=b"\x06"
        elif data==b"E":
            assert self.enabled and self.blocks==248
            self.identified=False
        else:super().writeDriverHex(hexdata,timeout)

def project(b,field=1,value="TESTH8"):
    rows=list(universal.memory_rows(b.radio))
    row=list(rows[0]);row[field]=value
    out=io.StringIO();w=csv.writer(out);w.writerow(chirp_common.Memory.CSV_FORMAT);w.writerow(row)
    return out.getvalue()

class UploadTests(unittest.TestCase):
    def run_upload(self,b,folder,text):
        return tdh8_upload.write_radio(b,folder,text,ROOT,"TIDRADIO","TD-H8")
    def test_approved(self):
        with tempfile.TemporaryDirectory() as folder:
            b=UploadTransport();before=b.raw
            n=self.run_upload(b,folder,project(b))
            self.assertEqual(n,1)
            self.assertEqual(b.blocks,248)
            self.assertEqual(b.raw,b.expected)
            self.assertEqual(tdh8.TDH8(str(Path(folder,"original.img"))).get_mmap().get_packed(),before)
            self.assertFalse(b.enabled)
            self.assertEqual(json.loads(Path(folder,"verification.json").read_text())["state"],"verified")
    def test_cancel(self):
        with tempfile.TemporaryDirectory() as folder:
            b=UploadTransport(False)
            self.assertEqual(self.run_upload(b,folder,project(b)),-1)
            self.assertEqual(b.blocks,0)
    def test_multiple_fields_add_and_delete(self):
        with tempfile.TemporaryDirectory() as folder:
            b=UploadTransport()
            rows=list(universal.memory_rows(b.radio))
            a=list(rows[0]); a[1]="UPDATED";a[2]="145.125000";a[3]="+";a[4]="0.600000";a[5]="Tone";a[6]="100.0";a[12]="NFM";a[15]="High"
            second=list(rows[1]);second[1]="SECOND"
            delete=int(rows[2][0])
            free=next(n for n in range(1,200) if b.radio.get_memory(n).empty)
            new=list(a);new[0]=str(free);new[1]="NEW"
            out=io.StringIO();w=csv.writer(out);w.writerow(chirp_common.Memory.CSV_FORMAT);w.writerows([a,second,new])
            n=tdh8_upload.write_radio(b,folder,out.getvalue(),ROOT,"TIDRADIO","TD-H8",str(delete))
            self.assertEqual(n,4)
            actual=tdh8.TDH8(str(Path(folder,"readback","original.img")))
            self.assertTrue(actual.get_memory(delete).empty)
            self.assertEqual(actual.get_memory(free).name,"NEW")
            self.assertEqual(actual.get_memory(int(a[0])).freq,145125000)
            self.assertEqual(actual.get_memory(int(a[0])).mode,"NFM")
            self.assertEqual(actual.get_memory(int(second[0])).name,"SECOND")
            self.assertEqual(json.loads(Path(folder,"verification.json").read_text())["state"],"verified")
    def test_mismatch_never_verified(self):
        class Corrupt(UploadTransport):
            def writeDriverHex(self,hexdata,timeout):
                super().writeDriverHex(hexdata,timeout)
                if hexdata=="45":self.raw=self.raw[:-1]+bytes([self.raw[-1]^1])
        with tempfile.TemporaryDirectory() as folder:
            b=Corrupt()
            self.assertEqual(self.run_upload(b,folder,project(b)),1)
            self.assertEqual(json.loads(Path(folder,"verification.json").read_text())["state"],"mismatch")
    def test_conflicting_delete_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            b=UploadTransport()
            n=list(universal.memory_rows(b.radio))[0][0]
            with self.assertRaisesRegex(ValueError,"Conflicting"):
                tdh8_upload.write_radio(b,folder,project(b),ROOT,"TIDRADIO","TD-H8",n)
            self.assertEqual(b.blocks,0)


class BleUploadTransport(UploadTransport):
    def requiresSeparateVerification(self):return True
    def verificationDeviceKey(self):return "a"*64
    def hasAttemptedMemoryWrite(self):return self.blocks>0

class BleUploadTests(unittest.TestCase):
    def upload(self,b,folder):
        return tdh8_upload.write_radio(b,str(folder),project(b),ROOT,"TIDRADIO","TD-H8")
    def fresh_read(self,b,folder,raw=None):
        reader=TDTransport(tdh8.TDH8,Path("upstream/tests/images")/(ROOT+".img"))
        reader.raw=b.raw if raw is None else raw
        universal.read_radio(reader,str(folder),ROOT,"TIDRADIO","TD-H8",True)
        self.assertFalse(any(packet.startswith(b"W") for packet in reader.sent))
    def test_acknowledged_wireless_write_waits_for_fresh_connection(self):
        import write_verification as verify
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);write=root/"001";write.mkdir();fresh=root/"002";fresh.mkdir()
            b=BleUploadTransport()
            self.assertEqual(self.upload(b,write),1)
            self.assertEqual(b.blocks,248)
            self.assertFalse(b.enabled)
            self.assertFalse((write/"readback").exists())
            self.assertEqual(json.loads(verify.pending_ble_info(root))["state"],"pending")
            self.assertEqual(json.loads((write/"verification.json").read_text())["state"],"pending")
            self.fresh_read(b,fresh)
            self.assertEqual(verify.verify_ble_pending(root,fresh,"b"*64,False),"different_device")
            self.assertEqual(json.loads(verify.pending_ble_info(root))["state"],"pending")
            self.assertEqual(verify.verify_ble_pending(root,fresh,"a"*64,False),"verified")
            self.assertEqual(verify.pending_ble_info(root),"{}")
            self.assertEqual(json.loads((write/"verification.json").read_text())["differentBytes"],0)
    def test_cancellation_never_creates_pending_journal(self):
        import write_verification as verify
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);write=root/"001";write.mkdir()
            b=BleUploadTransport(False)
            self.assertEqual(self.upload(b,write),-1)
            self.assertEqual(b.blocks,0)
            self.assertEqual(verify.pending_ble_info(root),"{}")
    def test_no_memory_sent_releases_recovery_guard(self):
        import write_verification as verify
        class BeforeWriteFailure(BleUploadTransport):
            def enableDriverUpload(self,raw):raise IOError("No write packets attempted")
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);write=root/"001";write.mkdir()
            b=BeforeWriteFailure()
            with self.assertRaisesRegex(IOError,"No write"):
                self.upload(b,write)
            self.assertEqual(b.blocks,0)
            self.assertEqual(verify.pending_ble_info(root),"{}")
    def test_partial_dropout_remains_pending_blocks_retry_and_can_resolve_mismatch(self):
        import write_verification as verify
        class Drop(BleUploadTransport):
            def writeDriverHex(self,hexdata,timeout):
                super().writeDriverHex(hexdata,timeout)
                if self.blocks==1:raise IOError("Bluetooth dropped")
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);write=root/"001";write.mkdir();fresh=root/"002";fresh.mkdir()
            b=Drop()
            with self.assertRaisesRegex(errors.RadioError,"Bluetooth dropped"): self.upload(b,write)
            self.assertEqual(b.blocks,1)
            self.assertFalse(b.enabled)
            self.assertEqual(json.loads(verify.pending_ble_info(root))["state"],"in_progress")
            another=root/"003";another.mkdir()
            nextb=BleUploadTransport()
            with self.assertRaisesRegex(ValueError,"Resolve the previous"):
                self.upload(nextb,another)
            self.assertEqual(nextb.blocks,0)
            self.fresh_read(b,fresh)
            self.assertEqual(verify.verify_ble_pending(root,fresh,"",False),"different_device")
            self.assertEqual(verify.verify_ble_pending(root,fresh,"a"*64,False),"mismatch")
            self.assertEqual(json.loads(verify.pending_ble_info(root))["state"],"mismatch")
            self.assertTrue(verify.acknowledge_ble_mismatch(root))
            self.assertEqual(verify.pending_ble_info(root),"{}")
            self.assertTrue((write/"original.img").is_file())
            self.assertTrue((write/"upload.img").is_file())
            self.assertEqual(json.loads((write/"verification.json").read_text())["state"],"mismatch")
    def test_lost_exit_response_can_be_verified_by_explicit_same_radio_usb_read(self):
        import write_verification as verify
        class ExitDrop(BleUploadTransport):
            def writeDriverHex(self,hexdata,timeout):
                super().writeDriverHex(hexdata,timeout)
                if hexdata=="45":raise IOError("Disconnected while exiting")
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);write=root/"001";write.mkdir();fresh=root/"002";fresh.mkdir()
            b=ExitDrop()
            with self.assertRaisesRegex(errors.RadioError,"refused to exit programming mode"):self.upload(b,write)
            self.assertEqual(b.blocks,248)
            self.assertEqual(json.loads(verify.pending_ble_info(root))["state"],"in_progress")
            self.fresh_read(b,fresh)
            self.assertEqual(verify.verify_ble_pending(root,fresh,"",False),"different_device")
            self.assertEqual(verify.verify_ble_pending(root,fresh,"",True),"verified")
            self.assertEqual(verify.pending_ble_info(root),"{}")
            self.assertFalse(json.loads((write/"verification.json").read_text())["acknowledged"])
