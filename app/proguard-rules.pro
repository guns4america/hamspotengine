# CHIRP Python modules invoke this Java bridge through Chaquopy reflection.
# Preserve the bridge and its callable public API, including optional methods
# discovered by Python hasattr(). Do not retain the entire Engine package.
-keep class com.guns4america.hamspot.engine.EngineActivity$SerialBridge {
    public *;
}