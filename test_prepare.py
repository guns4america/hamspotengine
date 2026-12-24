# SPDX-License-Identifier: GPL-3.0-or-later
import csv,io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from chirp import chirp_common
from chirp.drivers.baofeng_uv17Pro import UV17Pro
from chirp.drivers.uv5r import BaofengUV5RGeneric
import prepare
from driver_features import feature_info

def csv_rows(*rows):
    out=io.StringIO()
    w=csv.writer(out);w.writerow(chirp_common.Memory.CSV_FORMAT);w.writerows(rows)
    return out.getvalue()

class PrepareTests(unittest.TestCase):
    def setUp(self):
        self.base=Path("upstream/tests/images/Baofeng_UV-17Pro.img")
        self.r=UV17Pro(str(self.base))
        self.old=next(self.r.get_memory(n) for n in range(1,1001) if not self.r.get_memory(n).empty)
    def run_preview(self,folder,text,base=None,model="UV-17R"):
        return json.loads(prepare.prepare_image(str(base or self.base),str(Path(folder,"stage")),text,"","Baofeng",model))
    def test_features(self):
        f=feature_info(self.r)
        self.assertIn("FM",f["modes"])
        self.assertGreater(f["nameLength"],7)
        self.assertTrue(f["bands"])
    def test_name_preparation_and_other_slots_preserved(self):
        oldbytes=self.base.read_bytes()
        row=self.old.to_csv(); row[1]="Test17"
        with tempfile.TemporaryDirectory() as folder, patch.object(UV17Pro,"sync_out",side_effect=AssertionError("must never upload")):
            result=self.run_preview(folder,csv_rows(row))
            self.assertEqual(result["changed"],1)
            self.assertFalse(result["uploadAllowed"])
            staged=UV17Pro(str(Path(folder,"stage","prepared.img")))
            self.assertEqual(staged.get_memory(self.old.number).name,"Test17")
            self.assertEqual(result["changes"][0]["fields"]["Name"][1],"Test17")
            before,after=prepare._snapshot(self.r),prepare._snapshot(staged)
            self.assertEqual({n:v for n,v in before.items() if n!=self.old.number},{n:v for n,v in after.items() if n!=self.old.number})
            self.assertEqual(self.base.read_bytes(),oldbytes)
    def test_unchanged_preview(self):
        with tempfile.TemporaryDirectory() as folder:
            result=self.run_preview(folder,csv_rows(self.old.to_csv()))
            self.assertEqual(result["changed"],0)
    def test_invalid_name_and_duplicate_block(self):
        row=self.old.to_csv();row[1]="X"*100
        for text in (csv_rows(row),csv_rows(self.old.to_csv(),self.old.to_csv())):
            with tempfile.TemporaryDirectory() as folder:
                with self.assertRaises(ValueError):self.run_preview(folder,text)
                self.assertFalse(Path(folder,"stage","prepared.img").exists())
    def test_wrong_model_blocks(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError,"different radio"):
                self.run_preview(folder,csv_rows(self.old.to_csv()),model="UV-5R")
    def test_generic_driver_selection(self):
        row=self.old.to_csv();row[1]="Ready"
        with tempfile.TemporaryDirectory() as folder:
            result=json.loads(prepare.prepare_image(str(self.base),str(Path(folder,"stage")),csv_rows(row),"Baofeng_UV-17Pro","Baofeng","UV-17Pro"))
            self.assertEqual(result["changed"],1)
    def test_other_manufacturer_fixture(self):
        from chirp.drivers import ic2730
        from chirp import directory
        cls=directory.get_radio("Icom_IC-2730A")
        base=Path("upstream/tests/images/Icom_IC-2730A.img")
        r=cls(str(base))
        f=r.get_features()
        old=next(r.get_memory(n) for n in range(f.memory_bounds[0],f.memory_bounds[1]+1) if not r.get_memory(n).empty)
        row=old.to_csv();row[1]="LOCAL"
        with tempfile.TemporaryDirectory() as folder:
            identified=Path(folder,"original.img")
            r.save_mmap(str(identified))
            result=json.loads(prepare.prepare_image(str(identified),str(Path(folder,"stage")),csv_rows(row),"Icom_IC-2730A","Icom","IC-2730A"))
            self.assertEqual(result["changed"],1)
    def test_uv5r_fixture(self):
        base=Path("upstream/tests/images/Baofeng_UV-5R.img")
        r=BaofengUV5RGeneric(str(base))
        old=next(r.get_memory(n) for n in range(128) if not r.get_memory(n).empty)
        row=old.to_csv();row[1]="PTEST"
        with tempfile.TemporaryDirectory() as folder:
            result=self.run_preview(folder,csv_rows(row),base,"UV-5R")
            self.assertEqual(result["changed"],1)