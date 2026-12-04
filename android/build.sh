#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
: "${ANDROID_SDK_ROOT:?Set ANDROID_SDK_ROOT}"
TOOLS="$ANDROID_SDK_ROOT/build-tools/35.0.0"
ANDROID="$ANDROID_SDK_ROOT/platforms/android-35/android.jar"
mkdir -p build/classes build/dex
javac -encoding UTF-8 -source 8 -target 8 -classpath "$ANDROID" -d build/classes src/org/offset/mobile/MainActivity.java
jar cf build/classes.jar -C build/classes .
"$TOOLS/d8" --lib "$ANDROID" --min-api 26 --output build/dex build/classes.jar
"$TOOLS/aapt2" link -I "$ANDROID" --manifest AndroidManifest.xml -A assets -0 mp3 -0 ogg -0 wav -0 m4a -o build/unsigned.apk
(cd build/dex && zip -q ../unsigned.apk classes.dex)
"$TOOLS/zipalign" -f -p 4 build/unsigned.apk build/aligned.apk
if [ ! -f build/debug.keystore ]; then
keytool -genkeypair -keystore build/debug.keystore -storepass android -keypass android -alias androiddebugkey -dname 'CN=OFFSET Development' -keyalg RSA -keysize 2048 -validity 10000 >/dev/null 2>&1
fi
"$TOOLS/apksigner" sign --ks build/debug.keystore --ks-pass pass:android --out build/OFFSET-mobile-debug.apk build/aligned.apk
"$TOOLS/apksigner" verify --verbose build/OFFSET-mobile-debug.apk
