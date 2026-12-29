import java.util.Properties
plugins {
 id("com.android.application")
 id("com.chaquo.python")
}
val uploadSigning = Properties().apply { rootProject.file("release-signing.properties").takeIf { it.isFile }?.inputStream()?.use { load(it) } }
android {
 namespace = "com.guns4america.hamspot.engine"
 compileSdk = 37
 defaultConfig {
  applicationId = "com.guns4america.hamspotengine"
  minSdk = 26
  targetSdk = 36
  versionCode = 28
  versionName = "0.28"
  ndk { abiFilters += listOf("arm64-v8a") }
 }
 signingConfigs { if(uploadSigning.isNotEmpty()) create("upload") { storeFile = rootProject.file(uploadSigning.getProperty("storeFile")); storePassword = uploadSigning.getProperty("storePassword"); keyAlias = uploadSigning.getProperty("keyAlias"); keyPassword = uploadSigning.getProperty("keyPassword") } }
 val optimizedPreview = providers.gradleProperty("engineMinifyPreview").orNull == "true"
 buildTypes {
  release {
   isMinifyEnabled = true
   isShrinkResources = true
   proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
   if(uploadSigning.isNotEmpty()) signingConfig = signingConfigs.getByName("upload")
  }
  debug {
   applicationIdSuffix = ".preview"
   versionNameSuffix = "-preview"
   isMinifyEnabled = optimizedPreview
   isShrinkResources = optimizedPreview
   if(optimizedPreview) proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
  }
 }
 compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
}
chaquopy { defaultConfig { version = "3.15" } }
dependencies { implementation("com.google.android.play:app-update:2.1.0"); implementation("androidx.core:core:1.17.0"); implementation("com.github.mik3y:usb-serial-for-android:3.9.0") }