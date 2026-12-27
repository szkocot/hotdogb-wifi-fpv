#!/bin/sh
# Current hotdogb branch has no verified live radio/firmware profile.
# The original cepheus-only implementation is retained in Git history, not executed.
echo 'BLOCKED: hotdogb live/device operations unavailable; only offline development is enabled.' >&2
exit 78
