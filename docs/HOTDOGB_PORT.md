# Porting investigation: OnePlus 7T / `hotdogb`

## Verified target, not a guessed ABI

On 2026-12-27 the official [LineageOS hotdogb download API](https://download.lineageos.org/api/v2/devices/hotdogb/builds) identified the newest weekly as `lineage-24.0-20261225-nightly-hotdogb-signed.zip`, platform API 37, security patch 2026-12-01. The [official build targets](https://github.com/LineageOS/hudson/blob/main/lineage-build-targets) list `hotdogb userdebug lineage-24.0 W` (weekly). The API showed three builds on 2026-12-27, dated 11, 18 and 25 December, all officially distributed as `nightly`; no separate stable channel is listed for this device. The exact 25 December reference remains pinned; a future OTA can change the ABI and would require revalidation. The 305,867-byte official build manifest and 100,663,296-byte `boot.img` were downloaded only to a workstation for offline parsing; their SHA-256s matched the official listing. Nothing was flashed or changed on a phone.

The profile pins the official manifest's exact commits:

| Source | Revision |
| --- | --- |
| [Device tree](https://github.com/LineageOS/android_device_oneplus_hotdogb/tree/71768c77ded9885479c1335b07d92bcda9569219) | `71768c77ded9885479c1335b07d92bcda9569219` |
| [SM8150 shared tree](https://github.com/LineageOS/android_device_oneplus_sm8150-common/tree/7a9f8a29172ee3d99aa2e752d8528c4d0a0c8da2) | `7a9f8a29172ee3d99aa2e752d8528c4d0a0c8da2` |
| [Kernel tree](https://github.com/LineageOS/android_kernel_oneplus_sm8150/tree/8921b8bd4d7486255327d139eb9949ddb78430d5) | `8921b8bd4d7486255327d139eb9949ddb78430d5` |

- Source [Makefile](https://github.com/LineageOS/android_kernel_oneplus_sm8150/blob/8921b8bd4d7486255327d139eb9949ddb78430d5/Makefile) says 4.14.357-openela, **not** a modern GKI kernel merely because userspace is recent Android.
- [BoardConfigCommon.mk](https://github.com/LineageOS/android_device_oneplus_sm8150-common/blob/7a9f8a29172ee3d99aa2e752d8528c4d0a0c8da2/BoardConfigCommon.mk) selects `vendor/sm8150-perf_defconfig` and `vendor/oplus.config`, `msmnile`, `arm64-v8a`, and `wlan.ko:qca_cld3_wlan.ko`.
- The boot header (v2, 4096-byte pages) contains a 49,111,064-byte kernel Image. The embedded vermagic is `4.14.357-openela-perf-g8921b8bd4d74 SMP preempt mod_unload modversions aarch64`. The embedded `IKCONFIG` independently confirms `CONFIG_MODULES=y`, `CONFIG_MODULE_UNLOAD=y`, `CONFIG_MODVERSIONS=y`, `CONFIG_MODULE_SIG=n`, `CONFIG_QCA_CLD_WLAN=m`, `CONFIG_ICNSS=y`, `CONFIG_ICNSS_QMI=y`, `CONFIG_ARM_SMMU=y`, `CONFIG_KALLSYMS=y` and `CONFIG_KALLSYMS_ALL=y`. See [profile](../targets/hotdogb-lineage-24.0-20261225.json) for exact hashes, or rerun `tools/fpv verify-target` with official files.
- [Device firmware list](https://github.com/LineageOS/android_device_oneplus_hotdogb/blob/71768c77ded9885479c1335b07d92bcda9569219/proprietary-firmware.txt) references OnePlus 7T `HD1901_11_F.22`, including modem firmware. This is a *source reference*, not an observed `wlanmdsp.mbn` hash or active WLAN firmware on the user's HD1900. Recent Android userspace therefore does not prove a new RF firmware or compatible firmware table layout.

## Why not replace the kernel?

The target retains 4.14 ICNSS and QCACLD, and the actual configuration supports unloadable modules with versioned symbol CRCs and no module signing. An external module built against the exact release, matching toolchain/configuration and `Module.symvers`, is the safer candidate than modifying a boot partition. This is **not** proof that a module will load under normal LineageOS permissions (Android privilege, kernel and SELinux restrictions still apply), nor that it will operate the WLAN hardware. No attempt has been made to gain root or relax policies. Stock `boot.img` must be preserved. Never strip `__versions`, fake vermagic, force-load, substitute another firmware, or flash a guessed kernel.

The original Xiaomi kernel was a different 4.14.355 custom kernel with module checking disabled, and the live driver relied on private firmware/driver state, hard-coded device-specific addresses, DMA mappings and a global IOMMU fault-handler hook. Same SoC family does **not** guarantee the same firmware, addresses, IOMMU mapping, symbols, structure ABI or radio behavior. The exact LineageOS [`icnss.h`](https://github.com/LineageOS/android_kernel_oneplus_sm8150/blob/8921b8bd4d7486255327d139eb9949ddb78430d5/include/soc/qcom/icnss.h) does expose ICNSS interfaces; using documented driver-owned lifecycle/resources instead of taking over global fault handling is the preferred direction, but no raw device operations are safe to enable from source inspection alone.

## Remaining blockers before live RF

1. Confirm the installed firmware and exact release combination on the actual OnePlus after service, using approved read-only identity evidence, not a forced country setting or a test of raw registers. The official manifest and boot evidence pin only the reference build. The prior Mi 9 radio profile is deliberately not reused.
2. Obtain the exact kernel/driver build artifacts (matching toolchain and `Module.symvers`, real configured source) and confirm compatible interfaces. A plain source tarball cannot prove symbol CRC or private layout ABI. An active module is **not supplied** in this dev ZIP.
3. Design a module with bounded device-owned resources and an audited release path. Never program undocumented radio or DMA state from guesses. Verify that regulatory constraints remain enforced and monitor only the owner's own analog video; no transmit, no capture of anyone else's signal, no regulatory override.
4. Only after independent review and explicit owner approval, consider controlled hardware validation of the receive-only backend, including shutdown/unload, stop on interface change, normal Wi-Fi restoration and recovery. No phone operation is authorized by building or opening the current package.
5. A future single installer should be specific to the exact target build/firmware and reject mismatches before any device change; rollback unloads only its own module and removes its own APK (no persistent boot modification). Until then the single ordinary offline APK needs no kernel replacement, no root and no auxiliary installed package.

## Offline implementation

- The original code equated `__aarch64__` with live WCSS access; now architecture and live capture are separate. ARM64 hosts and Android can compile the file decoder, but no compiler flag enables uncertified live hardware on this fork.
- Host file decode tested with synthetic PAL 720×576 and NTSC 720×484 (the original DVR rounds NTSC down to 480 for the encoder). No received RF samples were used.
- APK embeds the Android arm64 offline executable, imports only a user-selected file with a 2 GiB limit, starts it without shell/root and displays frames via local-only TCP. APK compile and debug signature verified; execution on Android API 37 and native-executable access under its app sandbox remain unverified. Android hardware recording, performance, battery life, thermal behavior are also unverified.
- Device scripts and force-load build paths exit with an explicit block; the legacy driver source remains an auditable reference, not a runnable port. Release manifests and boot images are not distributed. The package is a ZIP of offline dev assets and corresponding source, not a flashable installer.
