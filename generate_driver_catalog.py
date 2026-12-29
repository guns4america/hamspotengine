# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate a catalog from the pinned CHIRP registry and audit fixture decoding."""
import builtins
import importlib
import json
import pathlib
import sys
builtins._ = lambda s: s
root = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(root / "app/src/main/python"))
from chirp import chirp_common, directory, drivers
from universal import memory_rows
from driver_features import feature_info
failed_modules = {}
for p in sorted(pathlib.Path(drivers.__file__).parent.glob("*.py")):
    if p.stem.startswith("_"):
        continue
    try:
        importlib.import_module("chirp.drivers." + p.stem)
    except Exception as exc:
        failed_modules[p.stem] = str(exc)
verified = {}
failures = {}
for p in sorted((root / "upstream/tests/images").glob("*.img")):
    try:
        radio = directory.get_radio_by_image(str(p))
        if not isinstance(radio, chirp_common.CloneModeRadio):
            continue
        features = radio.get_features()
        if features.has_sub_devices:
            for sub in radio.get_sub_devices():
                list(memory_rows(sub))
            continue
        rows = list(memory_rows(radio))
        key = directory.get_driver(type(radio))
        verified[key] = {"bounds": list(features.memory_bounds), "fixture": p.name, "channels": len(rows), "features": feature_info(radio)}
    except Exception as exc:
        failures[p.name] = str(exc)
entries = []
for key, cls in sorted(directory.DRV_TO_RADIO.items()):
    if not issubclass(cls, (chirp_common.CloneModeRadio, chirp_common.LiveRadio)):
        continue
    clone = issubclass(cls, chirp_common.CloneModeRadio)
    fixture = verified.get(key)
    # Only the simple serial transport is enabled in this phase. Native USB,
    # live-mode, detected-manager/sub-device and flow-controlled paths need more work.
    source = pathlib.Path(importlib.import_module(cls.__module__).__file__).read_text(encoding="utf-8")
    native = any(s in source for s in ("import usb", "from usb", "import serial", "from serial", "import hid", "from hid"))
    # CHIRP drivers may use per-model detect_from_serial, so validate against
    # the selected exact class at runtime before any clone if available.
    tdh8_family = cls.VENDOR == 'TIDRADIO' and cls.MODEL in ('TD-H8','TD-H8-HAM','TD-H8-GMRS') and cls.__module__ == 'chirp.drivers.tdh8'
    # A fixture is useful evidence, not an eligibility requirement. Native
    # USB and live-mode are separate transports; simple serial clone is beta.
    candidate = bool(clone and not native and not cls.HARDWARE_FLOW
                     and cls.sync_out is not chirp_common.CloneModeRadio.sync_out)
    if candidate and not fixture:
        try:
            f=cls(None).get_features()
            if not f.has_sub_devices and 0<=f.memory_bounds[0]<=f.memory_bounds[1]<=9999:
                inferred={"bounds":list(f.memory_bounds),"features":feature_info(cls(None))}
            else:
                candidate=False
                inferred=None
        except Exception:
            inferred=None
    else:
        inferred=None
    profile=fixture or inferred
    model = cls.MODEL + (" (" + cls.VARIANT + ")" if cls.VARIANT else "")
    entries.append(dict(id=key, module=cls.__module__, vendor=cls.VENDOR, model=model,
                        clone=clone, fixture=bool(fixture), readPreview=candidate, detectionFamily="TIDRADIO_TD-H8" if tdh8_family else None,
                        bounds=profile["bounds"] if profile else None, features=profile["features"] if profile else None))
    for alias in getattr(cls, "ALIASES", []):
        vendor = getattr(alias, "VENDOR", "") or cls.VENDOR
        amodel = getattr(alias, "MODEL", "") or cls.MODEL
        variant = getattr(alias, "VARIANT", "") or ""
        if variant: amodel += " (" + variant + ")"
        entries.append(dict(id=key, module=cls.__module__, vendor=vendor, model=amodel,
                            clone=clone, fixture=bool(fixture), readPreview=candidate,
                            bounds=profile["bounds"] if profile else None, features=profile["features"] if profile else None, alias=True))
for entry in entries:
    if entry["id"] == "Baofeng_UV-5RH_Pro":
        entry.update(readOnly=False,minimumEngineVersion=22,communitySource="NeumannTechTips/baofeng-5rh-pro-chirp@c3e2493ad3ee6f8060beb4be0c74e35f4964c767")
from nicfw880 import NicFW880
entries.append(dict(id=directory.get_driver(NicFW880),module="nicfw880",vendor=NicFW880.VENDOR,model=NicFW880.MODEL,clone=True,fixture=False,readPreview=True,readOnly=True,channelWritePreview=True,detectionFamily=None,bounds=[1,999],features=feature_info(NicFW880(None))))
entries.sort(key=lambda r:(r["vendor"].casefold(),r["model"].casefold(),r["id"]))
data={"sourceRevision":"8e8626a6fe53", "radios":entries}
target=root/"app/src/main/python/driver_catalog.json"
target.write_text(json.dumps(data, ensure_ascii=False, separators=(",",":")),encoding="utf-8")
main=root.parent/"HamSpot/app/src/main/assets/catalog/chirp-driver-catalog.json"
main.parent.mkdir(parents=True,exist_ok=True)
main.write_bytes(target.read_bytes())
report={"registered":len(directory.DRV_TO_RADIO),"catalog":len(entries),"fixturePassed":len(verified),"readPreview":sum(e["readPreview"] for e in entries),"moduleErrors":failed_modules,"fixtureErrors":failures}
(root/"driver-audit.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
print(json.dumps({k:v for k,v in report.items() if k!="fixtureErrors"}), "fixture failures", len(failures))