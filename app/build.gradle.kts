plugins {
 id("com.android.application")
 id("com.chaquo.python")
}
android {
 namespace = "com.guns4america.hamspot.engine"
 compileSdk = 37
 defaultConfig {
  applicationId = "com.guns4america.hamspotengine"
  minSdk = 26
  targetSdk = 36
  versionCode = 14
  versionName = "0.14"
  ndk { abiFilters += listOf("arm64-v8a") }
 }
 buildTypes { debug { applicationIdSuffix = ".preview"; versionNameSuffix = "-preview" } }
 compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
}
chaquopy { defaultConfig { version = "3.15" } }
dependencies { implementation("androidx.core:core:1.17.0"); implementation("com.github.mik3y:usb-serial-for-android:3.9.0") }