# WCSS live module — intentionally blocked

The inherited `wcss` module and helpers in this directory are the original **Xiaomi Mi 9** implementation, not a working `hotdogb` port. Do not build, force-load or run them on the OnePlus 7T. `setup.sh` / `build.sh` / `wcss/build-tools.sh` and the module Makefile fail closed pending a verified profile. No `.ko` is packaged; no boot image is modified. See [target evidence and remaining blockers](../docs/HOTDOGB_PORT.md).

The official LineageOS 24.0 kernel has versioned symbols and module support. A future exact-ABI module is preferable to replacing boot when technically sufficient. The current Android app is standalone, offline-only and needs no root or module.
