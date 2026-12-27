# SPDX-License-Identifier: GPL-3.0-or-later
"""Driver-controlled clone programming for hardware-unverified models."""
import json
import os
import shutil
from pathlib import Path
import prepare
import universal
import write_verification

def write_radio(bridge, folder, project, driver_id, vendor, model, deletion_text=""):
    entry=universal.selected_entry(driver_id,vendor,model)
    if entry.get("readOnly"):
        raise ValueError("This radio is read-only pending hardware verification")
    cls=universal.driver_for(entry)
    folder=Path(folder)
    universal.read_radio(bridge,str(folder),driver_id,vendor,model,True)
    base=folder/"original.img"
    report=json.loads(prepare.prepare_image(str(base),str(folder/"review"),project,driver_id,vendor,model,deletion_text))
    if not report["changed"]:
        return 0
    if report["warnings"]:
        raise ValueError("Resolve driver warnings before uploading: "+"; ".join(report["warnings"]))
    staged=folder/"review"/"prepared.img"
    radio=cls(str(staged))
    shutil.copyfile(staged,folder/"prepared.img")
    prompts=cls.get_prompts()
    lines=["EXPERIMENTAL: This model has not been hardware verified in HamSpot. Proceed at your own risk. An interrupted or incompatible clone can corrupt radio settings.",
           "%d changed memories; %d unmodified slots. The CHIRP driver controls the complete image upload."%(report["changed"],report["preserved"]),
           str(prompts.pre_upload or "")]
    for c in report["changes"]:
        lines.append("Memory %d%s: "%(c["memory"]," (DELETE)" if c["after"] is None else " (ADD)" if c["before"] is None else "")+"; ".join("%s %s -> %s"%(k,*v) for k,v in c["fields"].items()))
    if not bridge.confirmWrite("\n".join(lines)):
        return -1
    bridge.enableExperimentalUpload()
    try:
        radio.pipe=universal.SerialPipe(bridge,cls,upload=True)
        radio.status_fn=lambda s:bridge.report(int(s.cur),int(s.max),str(s.msg))
        radio.sync_out()
        if driver_id == "Baofeng_UV-5RH_Pro":
            # sync_out rebuilds the zone table and updates the programming timestamp.
            # Verify the actual uploaded image, while retaining the reviewed image separately.
            actual=folder/"uploaded.tmp"
            radio.save_mmap(str(actual))
            os.replace(actual,folder/"prepared.img")
    finally:
        bridge.disableWrites()
    write_verification.save_report(folder/"verification.json",{"state":"pending","reason":"Fresh readback required"})
    return report["changed"]
