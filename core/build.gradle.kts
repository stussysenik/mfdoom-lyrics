import org.jetbrains.kotlin.gradle.ExperimentalKotlinGradlePluginApi
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.kotlin.multiplatform)
    alias(libs.plugins.sqldelight)
}

kotlin {
    jvm {
        @OptIn(ExperimentalKotlinGradlePluginApi::class)
        compilerOptions { jvmTarget.set(JvmTarget.JVM_17) }
    }
    listOf(iosArm64(), iosSimulatorArm64()).forEach { target ->
        // Dynamic framework consumed directly by apps/ios via the KMP-provided
        // `embedAndSignAppleFrameworkForXcode` task (no CocoaPods). One baseName across
        // targets so the Swift `import DoomsdayCore` resolves on device and simulator.
        target.binaries.framework {
            baseName = "DoomsdayCore"
            isStatic = false
        }
    }

    sourceSets {
        commonMain.dependencies {
            implementation(libs.sqldelight.runtime)
            implementation(libs.coroutines.core)
        }
        jvmMain.dependencies {
            implementation(libs.sqldelight.sqlite.driver)
        }
        iosMain.dependencies {
            implementation(libs.sqldelight.native.driver)
        }
        jvmTest.dependencies {
            implementation(kotlin("test"))
            implementation(libs.coroutines.test)
        }
    }
}

sqldelight {
    databases {
        create("DoomDatabase") {
            packageName.set("com.doomsday.core.db")
        }
    }
}
