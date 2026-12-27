# hotdogb-wifi-fpv — experimental LineageOS port

**Development status: offline decoder + Android viewer work in host builds; live radio is NOT enabled.** This is a true GPL-2.0-only fork of [abdukir/mi9-wifi-fpv](https://github.com/abdukir/mi9-wifi-fpv) targeting the OnePlus 7T (`hotdogb`, SM8150-AC). Its eventual purpose is **receive-only** viewing of your own analog FPV signal. No RF profile has been validated for this handset, and no kernel module or firmware is packaged for installation yet.

The original Xiaomi implementation and its history are retained (see [upstream](https://github.com/abdukir/mi9-wifi-fpv/tree/b9248bf5ba4924a358df09e2d80166c1cef327e8)). The original radio setup was specific to a different kernel, firmware and phone. The inherited live RF and device-setup commands intentionally refuse to run. This fork never uses the original country-code override or force-load procedure.

## What is actually done

- Exact target: official `lineage-24.0-20261225-nightly-hotdogb-signed.zip` (Android API 37), Linux `4.14.357-openela-perf-g8921b8bd4d74`. Official [build list](https://download.lineageos.org/api/v2/devices/hotdogb/builds); SHA-256 verified boot and build manifest. As of 2026-12-27, the official hotdogb downloads were 11, 18 and 25 December, all LineageOS 24.0 `nightly` (API 37). The official [build schedule](https://github.com/LineageOS/hudson/blob/main/lineage-build-targets) marks `hotdogb userdebug lineage-24.0 W` (weekly). The nightly filename does not imply an unofficial experimental build, and there is no separate stable channel in that device listing. We keep the 25 December official release as the pinned reference rather than automatically changing target with weekly OTAs. See [the compatibility investigation](docs/HOTDOGB_PORT.md) and [pinned profile](targets/hotdogb-lineage-24.0-20261225.json).
- Host file-only receiver built and tested on arm64 macOS and x86_64 Linux CI, with the original kepyur DSP at its pinned revision. Native Android arm64 decoder built against the NDK's Android API 29 target, not a Linux/glibc executable. Host-generated PAL/NTSC captures decode into real pictures; no hardware test.
- Rootless Android APK (`com.hotdogb.fpv`) embeds the offline decoder. OPEN selects an existing `.beats` or `.cs16` file through Android's document picker; the decoder reads a bounded temporary copy and feeds the local viewer over loopback. STOP/backgrounding terminates playback. No `adb`, `su`, module loading, firmware access or Wi-Fi settings changes. DVR is inherited and saves to `Movies/HotdogbFPV`; Android execution, video/DVR and thermal performance are **not yet tested on a device**.
- No network-facing server: decoder defaults to no socket, or binds to `127.0.0.1` only if a port is requested. No RF tuning in the offline build. Loopback is not a security boundary against malicious local apps.

## One development bundle (not a flashable ZIP)

Build `rx/out/hotdogbfpv-offline.apk` or `rx/out/hotdogb-wifi-fpv-dev.zip` below. The **ordinary APK** contains the native offline decoder; there is no separate backend installation. The ZIP contains the APK, target metadata, internal SHA-256 checksums, corresponding GPL source and the optional `hotdogb-fpv-uninstall.zip` (also published separately). It is **not** a recovery / Magisk / kernel flashing package. It does not contain a boot image, kernel module, proprietary firmware, rooting utilities, or a live capture mechanism. The APK is development-key signed only. No installation onto any handset was attempted.

Rollback of the offline APK is ordinary application uninstallation. Use Android Settings to uninstall, or the optional [host-side ADB uninstaller](docs/UNINSTALL.md). It requires the user-selected serial, confirms `hotdogb`, warns of app-private data deletion, accepts a typed confirmation, rechecks identity/package and removes only `com.hotdogb.fpv`; shared recordings are not explicitly deleted. The uninstaller ZIP is **not flashable** and cannot remove a nonexistent live module. The recommended eventual live bundle, if/when proven, would contain an exact-ABI receive-only module plus APK and an explicit, reversible loader/unloader, not a replacement boot image by default. See the [outstanding blockers](docs/HOTDOGB_PORT.md#remaining-blockers-before-live-rf).

## Build and test without a phone

Prerequisites: git, Python 3, C++20 compiler, Android NDK (tested 30.0.16248370), JDK and Android SDK platform 35/build-tools 35.0.1 for the APK. No device tools or root needed.

```sh
bash rx/fetch-kepyur.sh                          # exact upstream commit, GPL-2.0
bash rx/build.sh host                           # fpvrx_host, simbeats
python3 tests/test_guard.py                     # fail-closed paths + artifact checks
python3 tests/test_uninstall.py                 # fake ADB only; no phone
python3 tests/test_offline_rx.py                # synthetic PAL and NTSC, ~0.42 GB temp per example
# --file is required; --serve is opt-in and loopback only.
export ANDROID_NDK_HOME=/path/to/ndk
export ANDROID_SDK=/path/to/sdk
bash rx/build.sh android-offline                # fpvrx_android
bash app/build.sh                              # APK + signature check
bash tools/package-dev.sh                       # dev ZIP + uninstall ZIP, clean checkout required
# or only the host-side uninstall ZIP:
python3 tools/package-uninstall.py
```

The host build's `x86` option remains an alias for `host` (including ARM64). Deliberately no `arm64` live build alias. For a manually generated synthetic file, `rx/out/simbeats sample.beats 0.65 --ntsc --offset -5e6 --snr 25` generates a ~416 MB capture; `rx/out/fpvrx_host --file sample.beats --fast --serve 0 --frames frames.rgba 8` decodes it without RF or networking. If using the GPL source archives shipped in the development bundle, extract the `kepyur-source.tar.gz` into `rx/third_party/kepyur`; the pinned file hash manifest also verifies an archive checkout, no Git metadata required.

Verify the latest pinned *official inputs* offline after obtaining exactly the two URLs from the profile (do not flash them):

```sh
tools/fpv status
tools/fpv verify-target --manifest /path/to/build-manifest.xml --boot /path/to/boot.img
```

This confirms the build/ABI evidence, **never** enables the live profile. `tools/fpv start`, `setup`, `wifi`, `ch` and the inherited device helpers refuse to run. The kernel module build is also blocked.

## Credits and Licence

GPL-2.0-only; [LICENSE](LICENSE). Original project [abdukir/mi9-wifi-fpv](https://github.com/abdukir/mi9-wifi-fpv), its source history and attribution are preserved. [kepyur](https://github.com/gilankpam/kepyur) by gilankpam supplies the analog FM/PAL/NTSC decoder and synthetic signal generator (pinned `3c9f51de9e75b96e75b0ef01772fdecc4b49eb98`, GPL-2.0; upstream credits [wifi-sdr](https://github.com/snokvist/wifi-sdr) and [fpvDROID](https://github.com/Auburn/fpvDROID)). Qualcomm qcacld-3.0 and the original InfiniR/kernel research are credited in the [historical upstream documentation](docs/HOW_IT_WORKS.md). No proprietary firmware included; not affiliated with OnePlus, Xiaomi, Qualcomm or LineageOS.

## CI and development releases

[Offline CI and DEV release](https://github.com/szkocot/hotdogb-wifi-fpv/actions/workflows/offline.yml) workflows test pushes and pull requests with the actual fail-closed tests, synthetic decodes and a localhost frame connection; then build and verify the APK, the non-flashable development ZIP and the optional uninstaller ZIP. The uninstaller tests use a fake ADB executable only. No device is used. The Ubuntu 24.04 host compiler is Clang 18.1.3, Python is pinned to 3.13.18, and Temurin JDK 21.0.13.1+2, Android platform-35 r02, Build Tools 35.0.1, and NDK r30 (`30.0.16248370`) are downloaded from their official sources with pinned lengths and SHA-256 checks in `ci/install-toolchains.sh`. The output is signed with a **temporary dev key** generated in runner-local storage, then the actual artifact is uploaded with a checksum manifest. No signing key is committed or included in artifacts.

The DEV ZIP includes both the APK and the uninstall ZIP. Only an explicitly pushed `vMAJOR.MINOR.PATCH-dev.N` tag in this fork can trigger automated publication of a GitHub **prerelease**, after the same tests and packaging succeed on that tag. It publishes the APK, the matching developer/source ZIP, separate APK-only uninstall ZIP and `SHA256SUMS`, verifying the exact artifact from that run rather than rebuilding it in a write-enabled job. Stable release tags, PRs and manually dispatched builds do not publish. The APK version fields follow the dev tag. Check downloaded files against `SHA256SUMS` using `sha256sum -c SHA256SUMS` (or `shasum -a 256 -c SHA256SUMS` on macOS).

**Signing and upgrades:** each CI run creates a fresh dev certificate, so an APK from a later run cannot update a differently signed earlier dev APK in place. Export anything you need, uninstall the earlier dev app, and install the new APK only when you choose to try it. Uninstalling clears app-local data. Release signing suitable for seamless upgrades would need a deliberately managed private key in protected signing infrastructure, not key bytes in Git or a shared debug key. None is configured; this is intentional for the offline development series.
