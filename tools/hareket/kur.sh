#!/usr/bin/env bash
# HyperFrames (Apache-2.0) ve GSAP'ı (ücretsiz "no charge" lisansı) indirir; depoya girmez. Tekrar çalıştırmak güvenli. ~20 sn.
set -euo pipefail
cd "$(dirname "$0")"
[ -d node_modules/hyperframes ] && [ -d node_modules/gsap ] || npm install --silent --no-audit --no-fund --no-package-lock
HYPERFRAMES_NO_TELEMETRY=1 DO_NOT_TRACK=1 npx hyperframes --version
