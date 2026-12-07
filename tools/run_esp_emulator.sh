#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HW="$ROOT/hardware/esp-emulator"
CACHE="$HW/.cache"
SRC="$CACHE/esp-emulator-src"
PARTS="$CACHE/parts"
VERSION="v1.3.0"
ESP_EMU="$(printenv ESP_EMU || command -v esp-emu || true)"

if [[ -z "$ESP_EMU" || ! -x "$ESP_EMU" ]]; then
  echo "Install the official Espressif esp-emu v1.3.0 release first:" >&2
  echo "https://github.com/espressif/esp-emulator/releases/tag/v1.3.0" >&2
  echo "Then rerun, or set ESP_EMU to the absolute binary path." >&2
  exit 2
fi
mkdir -p "$CACHE" "$PARTS"
if [[ ! -d "$SRC/.git" ]]; then
  git clone --depth 1 --branch "$VERSION" https://github.com/espressif/esp-emulator.git "$SRC"
fi
ACTUAL="$(git -C "$SRC" rev-parse --short HEAD)"
if [[ "$ACTUAL" != "d90f366" ]]; then
  echo "Pinned source mismatch: expected v1.3.0 commit d90f366, got $ACTUAL" >&2
  exit 3
fi
rm -rf "$CACHE/esp-part"
cp -a "$SRC/esp-part" "$CACHE/esp-part"
export ESP_COSIM_PROTO_DIR="$SRC/proto"
rustup target add wasm32-unknown-unknown >/dev/null
for part in potentiometer pushbutton; do
  cargo build --manifest-path "$SRC/examples/parts/$part/Cargo.toml" --release --target wasm32-unknown-unknown
  cp "$SRC/examples/parts/$part/target/wasm32-unknown-unknown/release/$part.wasm" "$PARTS/$part.wasm"
done
cargo test --manifest-path "$HW/parts/pondiq-led/Cargo.toml"
cargo build --manifest-path "$HW/parts/pondiq-led/Cargo.toml" --release --target wasm32-unknown-unknown
cp "$HW/parts/pondiq-led/target/wasm32-unknown-unknown/release/pondiq_led.wasm" "$PARTS/pondiq_led.wasm"
cd "$ROOT"
pio run -e esp32s3_emu
BUILD="$ROOT/.pio/build/esp32s3_emu"
ESPT="$HOME/.platformio/packages/tool-esptool/esptool"
BOOT_APP="$(find "$HOME/.platformio/packages" -name boot_app0.bin -print -quit 2>/dev/null || true)"
if [[ ! -f "$ESPT" ]]; then echo "PlatformIO esptool.py not found at $ESPT" >&2; exit 4; fi
MERGED="$CACHE/pondiq-esp32s3-v1.3.0.bin"
if [[ -n "$BOOT_APP" ]]; then
  "$ESPT" --chip esp32s3 merge-bin -o "$MERGED" --flash-mode dio --flash-freq 80m --flash-size 8MB 0x0 "$BUILD/bootloader.bin" 0x8000 "$BUILD/partitions.bin" 0xe000 "$BOOT_APP" 0x10000 "$BUILD/firmware.bin"
else
  "$ESPT" --chip esp32s3 merge-bin -o "$MERGED" --flash-mode dio --flash-freq 80m --flash-size 8MB 0x0 "$BUILD/bootloader.bin" 0x8000 "$BUILD/partitions.bin" 0x10000 "$BUILD/firmware.bin"
fi
exec "$ESP_EMU" --chip esp32s3 --firmware "$MERGED" --cosim-board "$HW/board.json" --control-tcp 127.0.0.1:5556 --cosim-log "$CACHE/pondiq-cosim-events.jsonl"
