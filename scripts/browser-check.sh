#!/usr/bin/env bash
# Serve fixture copies, then run the browser smoke test and axe scan in the Playwright image.
# Usage: scripts/browser-check.sh [screenshot-dir]
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath "${1:-/tmp/veriglot-web}")
mkdir -p "$out/nl" "$out/en"
cp tests/fixtures/broken/nl/messages.po "$out/nl/messages.po"
cp tests/fixtures/credit-matrix/en/messages.po "$out/en/messages.po"
# One entry whose translation holds a bidi control character (U+202E) and trailing whitespace.
printf '\nmsgid "bidiTest"\nmsgstr "Hello"\n' >>"$out/en/messages.po"
printf '\nmsgid "bidiTest"\nmsgstr "Hallo\xe2\x80\xae x "\n' >>"$out/nl/messages.po"
uv run python scripts/review_model_sample.py "$out"
: >"$out/url"
uv run veriglot review "$out/en/messages.po" "$out/nl/messages.po" --no-browser >"$out/url" &
server=$!
trap 'kill $server' EXIT
until [ -s "$out/url" ]; do sleep 0.2; done
docker run --rm --network host --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD:/w" -v "$out:/out" -w /w \
    mcr.microsoft.com/playwright:v1.65.1-noble@sha256:1507cbfc550a63a6b7396791ca4f00df17beb56342d2447b3f106c306f525579 bash -c '
    set -euo pipefail
    # The image has no pnpm: fetch its native binary, checked against a pinned hash.
    case $(uname -m) in
      x86_64) a=x64 sum=2ba135c7cf9c8d7f07760309b153ccc38be7c9048501bc907d8db1206ab813a5 ;;
      aarch64) a=arm64 sum=b3bcf0066137a886e97ff3becd76043faaaa329f4c40a2f8525493bfa8568c5a ;;
      *) echo "no pinned pnpm for $(uname -m)" >&2; exit 1 ;;
    esac
    curl -sSfo /tmp/pnpm.tgz "https://registry.npmjs.org/@pnpm/exe.linux-$a/-/exe.linux-$a-12.28.0.tgz"
    echo "$sum  /tmp/pnpm.tgz" | sha256sum -c --quiet
    tar xzf /tmp/pnpm.tgz -C /tmp package/pnpm
    mkdir /tmp/axe && cp scripts/browser-check/package.json scripts/browser-check/pnpm-lock.yaml scripts/browser-check.mjs /tmp/axe/
    /tmp/package/pnpm install --dir /tmp/axe --frozen-lockfile --reporter silent
    node /tmp/axe/browser-check.mjs "$0" "$1"
  ' "$(cat "$out/url")" /out/review.png
