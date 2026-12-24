# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only verification of acknowledged Baofeng programming operations."""
import json
from pathlib import Path
from chirp import chirp_common

def compare_images(model, expected, actual):
    if len(expected)!=len(actual):
        return {"state":"mismatch","differentBytes":None,"reason":"Clone image length differs"}
    if expected==actual:
        return {"state":"verified","differentBytes":0}
    differences=sum(a!=b for a,b in zip(expected,actual))
    # UV-5R firmware may clean stale data outside the standard channel records.
    # The entire standard channel and name arrays, including unused slots, must
    # match byte-for-byte. Never call this a full-image verification.
    if model=="UV-5R" and len(expected) in (0x1808,0x1948,0x1950):
        if expected[0:8]==actual[0:8] and expected[8:0x808]==actual[8:0x808] and expected[0x1008:0x1808]==actual[0x1008:0x1808]:
            return {"state":"channels_verified","differentBytes":differences,"reason":"Channel data and names match; non-channel bytes differ"}
    return {"state":"mismatch","differentBytes":differences}

def _raw(path):
    return chirp_common.CloneModeRadio._strip_metadata(path.read_bytes())[0]

def save_report(path,report):
    path=Path(path)
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(report),encoding="utf-8")
    tmp.replace(path)

def compare_pending(model,read_folder):
    """Compare ONLY the most recent prior prepared upload with acknowledged pending status."""
    # Generic clone backups occupy their own exact driver namespace.
    current=Path(read_folder)
    previous=sorted((p for p in current.parent.iterdir() if p.is_dir() and p.name<current.name and (p/"prepared.img").is_file()),key=lambda p:p.name,reverse=True)
    if not previous:return ""
    write=previous[0]
    status=write/"verification.json"
    # A canceled/failed newer attempt supersedes an older pending upload.
    if not status.is_file():return ""
    if json.loads(status.read_text(encoding="utf-8")).get("state")!="pending":return ""
    followup=write/"followup_verification.json"
    if followup.is_file():return ""
    report=compare_images(model,_raw(write/"prepared.img"),_raw(current/"original.img"))
    report["upload"]=write.name
    report["read"]=current.name
    save_report(current/"followup_verification.json",report)
    if report["state"] in ("verified","channels_verified"):
        save_report(followup,report)
    return report["state"]
