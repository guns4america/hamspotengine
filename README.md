# HamSpot Engine
Independent GPL-3.0-or-later Android app using the pinned CHIRP source baseline at revision 8e8626a6fe53aa3bac1222d61c51eb90a338a3aa (https://github.com/kk7ds/chirp).
Engine 0.12 supports hardware-verified full memory-list programming for Baofeng UV-5R, Baofeng UV-17R, TIDRADIO TD-H8 (exact normal-mode driver) and Yaesu FT-65R. Other driver-controlled USB reads remain experimental and preview-only; generic arbitrary uploads are not enabled. Original images and standard CHIRP memory CSV files can be exported. It is not a complete CHIRP port.
Build from this project using gradlew :app:assembleDebug. The pinned upstream CHIRP package is included in app/src/main/python/chirp. Full corresponding source, notices, dependencies, and build instructions must accompany any public distribution; the APK is currently a development preview. The HamSpot main app is independently maintained and exchanges ordinary CSV files.

Transport timing research reference: PocketCHIRP GPL engine repository https://github.com/mjwgeek/PocketCHIRP at b0c751ebe313bf531b263ae34d2533043c5c48ef. Its main application's USB implementation is not published; HamSpot uses its own USB bridge. Optional startup pacing is implemented independently in the GPL engine.

## Historical development milestones (0.5–0.6 and earlier)

The following describes early preview behavior, not the current release allowlist.

### Universal driver integration (preview)

Run python generate_driver_catalog.py from this repository beside HamSpot to regenerate the pinned registry catalog, fixture audit and matching HamSpot asset. The audit decodes ordinary memories from upstream sample images; it is not hardware verification. A driver-controlled read uses the exact catalog ID and vendor/model, CHIRP serial settings, optional model detection and the driver's sync_in method. Unsupported or ambiguous models fail closed. Live-mode, native USB, direct pyserial dependencies, subdevices and nonstandard flow-control paths need additional testing and integration. The existing two Baofeng packet-gated write paths remain independent.

The UV-17R single-name write was confirmed on physical hardware on 2026-12-24 (channel 001 displayed Test17). Generic upload remains disabled. Source fixture and transport tests: python -m unittest test_serial_bridge test_write_engine test_uv17_read test_universal, with app/src/main/python on PYTHONPATH.

## Driver-aware editor and offline preparation (0.5 preview)

The generated registry includes fixture-derived RadioFeatures for 364 drivers. HamSpot uses these profiles for channel bounds, name characters, supported modes, duplex, tone/DCS choices, tuning steps, power and scan options. Actual firmware and image features can differ; the selected CHIRP driver revalidates a fresh project against its saved image.

PrepareActivity has no USB implementation or upload operation. It accepts a granted HamSpot CSV, selects the latest original image in the matching driver-specific backup folder, calls prepare_image, validates changes, checks immutable field policy, encodes a new image, reloads it and compares requested fields and all unchanged decoded memories. The original image hash is checked before publishing a separate private candidate and review. Generic sync_out remains disabled. The existing restricted UV-5R and UV-17R write pathways are unchanged. Use test_prepare in addition to the other regression suites. This is decoded-memory verification, not proof that arbitrary firmware settings are byte-for-byte invariant; prepared images are not upload-authorized.

## TD-H8 family detection (0.6 preview)

The TD-H8 root uses CHIRP's registered detector and may resolve to the fixture-tested TD-H8, TD-H8-HAM, TD-H8-GMRS or TD-H8-HAM (G3) driver. Exact variant selections reject a different detected class. Unrelated models and variants without fixture coverage remain blocked. TD-H8 transport restricts outgoing data to known identity/ACK/read frames and validates response headers and lengths. Completed generic downloads are staged outside the permanent backup folders, then moved to the exact detected driver's backup namespace. HamSpot asks before applying the read to the actual variant project. test_tdh8 exercises all four actual driver fixtures, wrong model rejection, corrupted responses and offline preparation. No generic upload is enabled.

## Hardware verification (2026-12-24)

- UV-5R: 24 channel updates, six explicit deletions; all channel and name bytes matched, with 22 non-channel bytes differing.
- UV-17R: 22 additions and two updates; 24 channels, exact 33,664-byte readback. Physical deletion testing remains pending.
- TD-H8: full memory-list write physically verified on the exact normal-mode radio. Other detected variants are not upload-enabled.
- FT-65R: 24 updates and four deletions; complete automatic clone image match. FT-65E remains read-only in preview.

## 0.12 verification workflow

Fresh original backup and explicit change review precede every upload. The Baofeng verification path waits for a user-confirmed power cycle, then establishes a fresh read-only connection and compares against the latest acknowledged pending prepared image. Exact whole-image matches and UV-5R channel/name-only matches are reported distinctly. An unacknowledged newer preparation blocks comparison with an older pending upload. No follow-up verification sends write packets.

Run the full engine suite with PYTHONPATH=app/src/main/python and python -m unittest discover -p test_*.py. Build debug and release bundles with gradlew.bat assembleDebug bundleRelease. Release distribution requires the matching signed upload bundle and corresponding GPL source from this exact revision.

Baofeng UV-5R and UV-17R: after an acknowledged upload, USB is closed and the operator must switch the radio OFF and back ON before confirming a separate read-only verification. Verify later preserves pending status; the next successful read may resolve it. No automatic same-session readback is attempted.


## 0.13 experimental CHIRP programming

The fixture audit is no longer a prerequisite for ordinary serial clone-mode
drivers. The pinned catalog has 618 entries, 534 eligible for generic USB
serial read/write (including 173 without a passing local image fixture).
The existing UV-5R, UV-17R, exact normal-mode TD-H8 and exact FT-65R upload
implementations remain preferred. Eligibility is not proof of hardware
compatibility.

For experimental clone drivers, download the exact radio first and retain its
original image; apply user edits and explicit deletions to a separate copy,
validate the driver result and all unlisted memories, show the complete change
review and risk warning, and only then permit driver-controlled sync_out.
Close USB before asking the operator to prepare the radio for a separate
read-only verification. No automatic retry of the upload is performed.
A mismatch is reported rather than assumed successful. The review checks memory
records, not a per-model byte allowlist; firmware-specific non-memory changes
can occur. Drivers for live-mode, multi-subdevice, native transport, unsupported
flow control and failed module imports need their own integration before enablement.

The user can share a compatibility report with model, driver, engine version,
Android version and coarse operation outcome. No radio image, memory list or
raw USB data is shared by default. There is no automatic telemetry or central
report server in this version.


## Bluetooth LE transport preview

The Java SerialTransport boundary separates USB and BLE UART byte streams from the
existing driver-controlled CHIRP frame validation and review gates. The generic
programmer has an explicit USB / Bluetooth selector. Bluetooth requires user
permission, a manual device selection and an explicitly recognized UART GATT
profile (FF00/FF01/FF02, Nordic UART or HM-10). These profiles are transport
candidates, not a claim of compatibility with any radio generation or adapter.
Serial settings remain fixed over BLE; hardware flow-control changes are not
supported. An unsupported profile or parameter change fails without falling
back to another device. BLE uploads are disabled independently at the UI and
operation/approval boundaries. USB retains its existing read/write workflow.

Tests: run the Python suite as above. The standalone BLE FIFO tests can be run
with javac -d build/ble-jvm-tests app/src/main/java/com/guns4america/hamspot/engine/BleRxBuffer.java BleRxBufferTest.java
then java -cp build/ble-jvm-tests com.guns4america.hamspot.engine.BleRxBufferTest.
The TD-H8 BLE fixture exercises the real CHIRP download through a serial adapter
without modem-control pins. Physical BLE service, handshake and image verification
must be checked on the user's radio before implementing any Bluetooth upload.

Physical validation (2026-12-24): Pixel 11 Pro XL, stock normal-mode
TIDRADIO TD-H8, built-in BLE UART. Successfully detected the exact driver,
downloaded 24 memories, saved the original image, and disconnected. Both the
complete saved image and exported CSV hashes matched the latest prior USB
post-write readback. Bluetooth writes remain disabled pending implementation
and separate physical upload/readback validation. This validates this tested
radio, not all TD-H8 generations or external adapters.


## TD-H8 Bluetooth upload preview

The preceding read-only stage has been extended for the exact normal-mode
TD-H8 driver only. Other radio write paths remain USB-only. BLE must negotiate
an ATT payload of at least 37 bytes before the fresh backup; no reviewed
memory frame is split or sent on an unsupported connection. The exact radio
identity, approved clone bytes, ordered block addresses, checksum and each
radio acknowledgement remain enforced by the existing TD-H8 path.

An on-device recovery journal records the approved image, intended change
count and a hash of the selected BLE address before sending memory packets.
The application releases the upload connection and makes one fresh read-only
reconnection attempt (including after an ambiguous disconnect). The entire
raw clone image must match. If reconnection fails, pending verification is
retained across activity/process restarts and blocks another upload. A later
read of the same Bluetooth device or an explicitly confirmed same-radio USB
read can resolve it. A mismatch requires a separate acknowledgement after
inspection; no upload is retried automatically. All original and reviewed
images are retained. 76 Python regression tests pass, including interrupted
upload, cancelled approval, wrong-device verification, mismatch recovery and
lost exit-response cases. Physical Bluetooth upload validation is still pending.

## 0.26 external BLE programming (2026-12-28)

Physical read, write and readback were confirmed by the developer on the Baofeng UV-5R, UV-17R and exact normal-mode TIDRADIO TD-H8 using the TIDRADIO TD-BL-2 BLE UART adapter. The identified adapter's separate OEM control channel is used to query baud, correct it during a read session if necessary, and verify it before adapter-based uploads. Upload sessions require complete unsplit radio write frames and do not reset the adapter or retry memory writes automatically. Other radio/adapter combinations are not thereby hardware verified.

Fresh original images and explicit review precede programming. A persistent recovery journal is saved before memory writes, including Baofeng uploads, and blocks further uploads for that radio model until separate read-only verification or explicit mismatch acknowledgement. Power-cycle the Baofeng radio before verification and confirm the same physical radio is attached; the dongle address identifies the adapter, not the radio. Native TD-H8 BLE retains its existing automatic readback path. Exact images and UV-5R channel/name-only matches are reported separately.

## R8 optimization (Engine 0.27)

Release builds enable R8 and resource shrinking. To test optimization with HamSpot Preview, build with gradlew.bat assembleDebug -PengineMinifyPreview=true. The keep rule retains the public Python/Java serial bridge methods, including dynamically discovered verification methods. All 83 Python tests and four JVM transport/diagnostic test programs passed; all 24 public bridge methods retained in debug and release mapping, and the 29 packaged asset/native entries matched the previous release. Developer confirmed physical USB and Bluetooth dongle read/write on the optimized preview. Other model-specific compatibility remains dependent on verification.
