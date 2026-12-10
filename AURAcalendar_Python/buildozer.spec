[app]
title = AURAcalendar
package.name = auracalendar
package.domain = com.aura
source.dir = .
source.include_exts = py,kv,png,jpg,jpeg,webp,wav,json,txt
version = 2.4.0
requirements = python3,kivy,plyer,pillow
orientation = portrait
fullscreen = 0
android.permissions = VIBRATE,POST_NOTIFICATIONS,READ_MEDIA_IMAGES,READ_EXTERNAL_STORAGE,RECEIVE_BOOT_COMPLETED,SCHEDULE_EXACT_ALARM
android.api = 35
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = False
android.add_src = android_src
android.extra_manifest_application_arguments = android_extra_manifest.xml
android.gradle_dependencies =
android.enable_androidx = True

[buildozer]
log_level = 2
warn_on_root = 1
