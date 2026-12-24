# HamSpot Engine
Independent GPL-3.0-or-later Android app using CHIRP's unmodified source at revision 8e8626a6fe53aa3bac1222d61c51eb90a338a3aa (https://github.com/kk7ds/chirp).
The initial preview supports read-only USB cloning of the Baofeng UV-5R. Original images and standard CHIRP memory CSV files can be exported by the user. It is not a complete CHIRP port.
Build from this project using gradlew :app:assembleDebug. The pinned upstream CHIRP package is included in app/src/main/python/chirp. Full corresponding source, notices, dependencies, and build instructions must accompany any public distribution; the APK is currently a development preview. The HamSpot main app is independently maintained and exchanges ordinary CSV files.

Transport timing research reference: PocketCHIRP GPL engine repository https://github.com/mjwgeek/PocketCHIRP at b0c751ebe313bf531b263ae34d2533043c5c48ef. Its main application's USB implementation is not published; HamSpot uses its own USB bridge. Optional startup pacing is implemented independently in the GPL engine.
