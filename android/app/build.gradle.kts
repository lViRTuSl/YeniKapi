import java.util.Properties
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("com.google.devtools.ksp")
}

val abiList = listOf("arm64-v8a", "armeabi-v7a", "x86_64")

// Tek sürüm kaynağı: depo kökündeki VERSION (ör. 0.3.0 -> versionCode 300)
val appVersion = rootProject.file("../VERSION").readText().trim()
val appVersionCode = appVersion.split(".").map { it.toInt() }.let { (a, b, c) -> a * 10000 + b * 100 + c }

// İmza: CI'da ortam değişkenleri, yerelde keystore.properties; yoksa debug anahtarı.
val ksProps = Properties().apply {
    val f = rootProject.file("keystore.properties"); if (f.exists()) f.inputStream().use { load(it) }
}
fun signProp(env: String, key: String): String? = System.getenv(env)?.takeIf { it.isNotBlank() } ?: ksProps.getProperty(key)
val releaseStore = signProp("ANDROID_KEYSTORE_FILE", "storeFile")

android {
    namespace = "com.virtus.yenikapi"
    compileSdk = 35
    ndkVersion = "27.2.12479018"

    defaultConfig {
        applicationId = "com.virtus.yenikapi"
        minSdk = 29
        targetSdk = 35
        versionCode = appVersionCode
        versionName = appVersion
        ndk { abiFilters += abiList }
        externalNativeBuild { cmake { arguments += "-DANDROID_STL=none" } }
    }

    signingConfigs {
        if (releaseStore != null) create("release") {
            storeFile = file(releaseStore)
            storePassword = signProp("ANDROID_KEYSTORE_PASSWORD", "storePassword")
            keyAlias = signProp("ANDROID_KEY_ALIAS", "keyAlias")
            keyPassword = signProp("ANDROID_KEY_PASSWORD", "keyPassword")
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = signingConfigs.findByName("release") ?: signingConfigs.getByName("debug")
        }
    }
    splits {
        abi { isEnable = true; reset(); include(*abiList.toTypedArray()); isUniversalApk = true }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures { compose = true; buildConfig = true }
    externalNativeBuild { cmake { path = file("src/main/cpp/CMakeLists.txt") } }
    packaging { jniLibs { useLegacyPackaging = true } }
    testOptions {
        unitTests {
            isIncludeAndroidResources = true
            all { it.systemProperty("roborazzi.test.record", "true") }
        }
    }
}

// hev-socks5-tunnel (tun2socks) ndk-build ile derlenir -> src/main/jniLibs
val ndkBuild by tasks.registering(Exec::class) {
    group = "build"
    val ndkDir = android.ndkDirectory
    val win = System.getProperty("os.name").startsWith("Windows", true)
    executable = if (win) "$ndkDir\\ndk-build.cmd" else "$ndkDir/ndk-build"
    args(
        "NDK_PROJECT_PATH=build/intermediates/ndkBuild",
        "NDK_LIBS_OUT=src/main/jniLibs",
        "APP_BUILD_SCRIPT=src/main/jni/Android.mk",
        "NDK_APPLICATION_MK=src/main/jni/Application.mk",
        "APP_MODULES=hev-socks5-tunnel",
        "-j${Runtime.getRuntime().availableProcessors()}"
    )
    inputs.dir("src/main/jni")
    outputs.dir("src/main/jniLibs")
}
tasks.named("preBuild") { dependsOn(ndkBuild) }

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2025.05.00")
    implementation(composeBom)
    implementation("androidx.core:core-ktx:1.16.0")
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.9.0")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.9.0")
    implementation("androidx.navigation:navigation-compose:2.9.0")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.glance:glance-appwidget:1.1.1")
    implementation("androidx.glance:glance-material3:1.1.1")
    implementation("androidx.work:work-runtime-ktx:2.10.1")
    implementation("androidx.room:room-runtime:2.7.1")
    implementation("androidx.room:room-ktx:2.7.1")
    ksp("androidx.room:room-compiler:2.7.1")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2")
    testImplementation("junit:junit:4.13.2")
    // Ekran görüntüsü testleri (küçük ekran + büyük yazı tipi)
    testImplementation("org.robolectric:robolectric:4.14.1")
    testImplementation("io.github.takahirom.roborazzi:roborazzi:1.43.0")
    testImplementation("io.github.takahirom.roborazzi:roborazzi-compose:1.43.0")
    testImplementation("androidx.compose.ui:ui-test-junit4")
    testImplementation("androidx.test:core:1.6.1")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
}

// Yenilikler: depo kökündeki CHANGELOG.md uygulamaya gömülür (Kılavuz > Yenilikler)
val changelogDir = layout.buildDirectory.dir("generated/changelog")
val copyChangelog by tasks.registering(Copy::class) {
    from(rootProject.file("../CHANGELOG.md"))
    into(changelogDir)
}
android.sourceSets["main"].assets.srcDir(changelogDir)
tasks.matching { it.name.startsWith("merge") && it.name.endsWith("Assets") || it.name.startsWith("generate") && it.name.endsWith("LintModel") || it.name.startsWith("lintAnalyze") }
    .configureEach { dependsOn(copyChangelog) }
tasks.named("preBuild") { dependsOn(copyChangelog) }
