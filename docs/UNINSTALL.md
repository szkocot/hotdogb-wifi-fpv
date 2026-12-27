# Uninstall Hotdogb FPV (OFFLINE DEV)

**This ZIP is a host-side uninstaller, not a recovery/Magisk/flashable ZIP.** It contains no kernel, boot image, module, firmware, rooting or flashing mechanism. No live RF backend is installed by the current DEV APK, so there is no kernel module to remove.

## Easiest: use Android Settings

On your own phone, stop playback, export any captures or recordings you want to keep, then open **Settings → Apps → Hotdogb FPV (offline) → Uninstall**. Android removes `com.hotdogb.fpv` and its app-private data and cache. Shared DVR exports under `Movies/HotdogbFPV` are not explicitly deleted by this uninstaller; back them up first and manage them manually if desired.

This also applies before upgrading from a DEV APK signed with a different temporary key. Do not expect app-private settings or cache to survive uninstalling.

## Optional host-side ADB uninstaller

On your own computer with Android Platform Tools, unzip `hotdogb-fpv-uninstall.zip`. With your own phone running normal, authorized Android (not recovery or fastboot), you can verify the checksums (`shasum -a 256 -c SHA256SUMS` on macOS, `sha256sum -c SHA256SUMS` on Linux). Then list authorized devices:

```sh
adb devices -l
sh uninstall.sh --serial YOUR_DEVICE_SERIAL
```

The script requires the explicitly selected serial, checks Android device state and the `hotdogb` codename, checks for the exact package, warns about package/app-private data deletion for Android users on the selected phone, then requires typing `UNINSTALL com.hotdogb.fpv`. Anything else or EOF cancels. It rechecks identity/package before attempting removal and verifies the result. If not installed it does nothing. It refuses unverified devices; use Settings instead if identity is unavailable. It never uses root, fastboot, mass deletion, a different package, `rm`, system settings or a kernel command. No uninstall has been performed on actual hardware; CI tests a fake `adb` executable only.

A future separately validated live RF backend would need its own exact-version unloader and rollback procedure. This ZIP deliberately does not pretend to uninstall a not-yet-built module or restore a boot image.
