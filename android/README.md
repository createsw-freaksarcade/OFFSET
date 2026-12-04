# OFFSET Mobile

Android 8.0+ native 4-key mobile port. Supports portrait and landscape,
multitouch lanes, long notes, pause/resume and timing adjustment. The APK
bundles 121 songs and 531 charts, so it is about 688 MB.

## Install

Download `build/OFFSET-mobile-debug.apk` from this repository and install it on
your Android device. Allow installation from this source when Android prompts.

## Build

Requires JDK 21 and Android SDK platform 35 / build tools 35.0.0.

```sh
python3 prepare_assets.py ..
ANDROID_SDK_ROOT=/path/to/android-sdk ./build.sh
```

The build script creates a debug-signed APK. Keep the generated key to install
future builds as updates.

This is a playable mobile prototype. Desktop video backgrounds, modifiers,
original desktop interface, records and downloader are not included. Physical
device audio latency and touch performance have not been validated.
