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
    if model=="UV-98 (nicFW880)":
        previous=[p for p in previous if (p/"verification.json").is_file()]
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
        if model=="UV-98 (nicFW880)":
            save_report(status,dict(report,transport="nicfw_usb"))
    return report["state"]


# Durable TD-H8 BLE recovery journal. This is deliberately separate from the
# existing USB pending-upload protocol: only a fresh clone of the same BLE
# address (or an explicitly confirmed same radio over USB) may verify it.
_BLE_MARKER="ble_upload.json"
_BLE_PENDING={"in_progress","pending","mismatch"}
_BLE_STATES=_BLE_PENDING|{"verified","channels_verified","not_started","acknowledged_mismatch"}
_TDH8_ID=("TIDRADIO_TD-H8","TIDRADIO","TD-H8")

def _exact_tdh8(folder):
    identity=json.loads((Path(folder)/"identity.json").read_text(encoding="utf8"))
    return tuple(identity.get(k) for k in ("id","vendor","model"))==_TDH8_ID

def _ble_image(folder, model):
    return Path(folder)/("upload.img" if model=="TD-H8" else "prepared.img")

def _valid_ble_model(model):
    return model in ("TD-H8","UV-5R","UV-17R")

def _valid_ble_count(model, changed):
    return type(changed) is int and 1<=changed<=({"TD-H8":199,"UV-5R":128,"UV-17R":1000}.get(model,0))

def _read_ble_marker(folder):
    import re
    folder=Path(folder)
    marker=folder/_BLE_MARKER
    if marker.stat().st_size>16384:
        raise ValueError("Invalid Bluetooth recovery journal")
    data=json.loads(marker.read_text(encoding="utf8"))
    model=data.get("model","TD-H8")
    if (not _valid_ble_model(model) or data.get("state") not in _BLE_STATES or
        not re.fullmatch(r"[0-9a-f]{64}",str(data.get("deviceKey",""))) or
        not _valid_ble_count(model,data.get("changed")) or
        type(data.get("acknowledged")) is not bool or
        not _ble_image(folder,model).is_file() or
        not (folder/"original.img").is_file()):
        raise ValueError("Invalid Bluetooth recovery journal")
    return data

def begin_ble_upload(folder,device_key,changed,model="TD-H8"):
    import re
    folder=Path(folder)
    if (not _valid_ble_model(model) or (model=="TD-H8" and not _exact_tdh8(folder)) or not re.fullmatch(r"[0-9a-f]{64}",device_key) or
        not _valid_ble_count(model,changed) or not (folder/"original.img").is_file() or
        not _ble_image(folder,model).is_file() or (folder/_BLE_MARKER).exists()):
        raise ValueError("Cannot create Bluetooth recovery journal")
    if _pending_ble(folder.parent) is not None:
        raise ValueError("Resolve the previous Bluetooth upload before writing again")
    save_report(folder/_BLE_MARKER,{"state":"in_progress","deviceKey":device_key,
                                   "changed":changed,"acknowledged":False,"model":model})

def mark_ble_not_started(folder):
    folder=Path(folder)
    data=_read_ble_marker(folder)
    data["state"]="not_started"
    save_report(folder/_BLE_MARKER,data)

def mark_ble_acknowledged(folder):
    folder=Path(folder)
    data=_read_ble_marker(folder)
    data.update(state="pending",acknowledged=True)
    save_report(folder/_BLE_MARKER,data)
    save_report(folder/"verification.json",{"state":"pending","transport":"ble"})

def _pending_ble(root):
    root=Path(root)
    if not root.is_dir(): return None
    for folder in sorted(root.iterdir(),key=lambda p:p.name,reverse=True):
        if not folder.is_dir() or not (folder/_BLE_MARKER).is_file(): continue
        data=_read_ble_marker(folder)
        if data["state"] in _BLE_PENDING:
            return folder,data
    return None

def pending_ble_info(root):
    found=_pending_ble(root)
    if found is None:return "{}"
    folder,data=found
    return json.dumps(dict(data,folder=folder.name))

def verify_ble_pending(root,read_folder,device_key="",usb_confirmed=False,model="TD-H8",same_radio_confirmed=False):
    found=_pending_ble(root)
    if found is None:return ""
    folder,data=found
    current=Path(read_folder)
    if not usb_confirmed and device_key!=data["deviceKey"]:return "different_device"
    if data.get("model","TD-H8")!=model:return "different_model"
    if model=="TD-H8" and not _exact_tdh8(current):return "different_model"
    if model!="TD-H8" and not (usb_confirmed or same_radio_confirmed):return "confirmation_required"
    report=compare_images(model,_raw(_ble_image(folder,model)),_raw(current/"original.img"))
    report.update(transport="ble",upload=folder.name,read=current.name,
                  acknowledged=data["acknowledged"])
    save_report(current/"followup_verification.json",report)
    save_report(folder/"verification.json",report)
    data["state"]=report["state"]
    data["readback"]=str(current.relative_to(Path(root))) if current.is_relative_to(Path(root)) else current.name
    save_report(folder/_BLE_MARKER,data)
    return report["state"]

def acknowledge_ble_mismatch(root):
    found=_pending_ble(root)
    if found is None:return False
    folder,data=found
    if data["state"]!="mismatch":return False
    # Keep the original, reviewed and readback images and the mismatch report.
    data["state"]="acknowledged_mismatch"
    save_report(folder/_BLE_MARKER,data)
    return True
