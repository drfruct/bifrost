# Homebrew rust (/opt/homebrew/bin) has no thumbv7em target, use rustup instead
export PATH := $(HOME)/.cargo/bin:$(PATH)
# Some crates (nrf-pac) ship their own nightly rust-toolchain file, keep rustup from switching to it
export RUSTUP_TOOLCHAIN := stable

HEX      = app.hex
DFU_PKG  = dfu_package.zip
PORT    ?= $(shell ls /dev/tty.usbmodem* 2>/dev/null | head -1)
# Read the log from cu.*, not tty.*: on macOS tty.* waits for DCD and may hang on open
LOG_PORT ?= $(shell ls /dev/cu.usbmodem* 2>/dev/null | head -1)

# Host triple for host-side builds (tests, tools); .cargo/config.toml defaults to thumbv7em
HOST     = $(shell rustc -vV | sed -n 's/host: //p')
MIDIMON  = tools/midimon/Cargo.toml
# make monitor ARGS='Bifrost 60'
ARGS    ?=

.PHONY: build flash log test monitor panel mainboard clean

build:
	cargo build --release -p bifrost-fw
	cargo objcopy --release -p bifrost-fw --bin bifrost -- -O ihex $(HEX)
	cargo size --release -p bifrost-fw --bin bifrost

# Hardware-independent logic tests run on the host, not on thumbv7em from .cargo/config.toml
test:
	cargo test -p bifrost-core --target $(HOST)
	cargo test --manifest-path $(MIDIMON) --target $(HOST)
	python3 -m unittest discover -s tools/panel
	python3 -m unittest discover -s tools/mainboard

# Panel drilling template and label sheet from cad/params.csv (fails on layout violations)
PANEL_OUT = docs/hardware/panel
panel:
	python3 tools/panel/panel.py cad/params.csv $(PANEL_OUT)
	rsvg-convert -f pdf $(PANEL_OUT)/drill-template.svg -o $(PANEL_OUT)/drill-template.pdf
	rsvg-convert -f pdf $(PANEL_OUT)/labels.svg -o $(PANEL_OUT)/labels.pdf
	@echo "Шаблоны готовы: $(PANEL_OUT)/drill-template.pdf и labels.pdf. Печатать в масштабе 100%."

# Main board layout 1:1 (top and solder side) and the wire table from cad/params.csv
MAINBOARD_OUT = docs/hardware/mainboard
mainboard:
	python3 tools/mainboard/mainboard.py cad/params.csv $(MAINBOARD_OUT)
	rsvg-convert -f pdf $(MAINBOARD_OUT)/top.svg -o $(MAINBOARD_OUT)/top.pdf
	rsvg-convert -f pdf $(MAINBOARD_OUT)/bottom.svg -o $(MAINBOARD_OUT)/bottom.pdf
	@echo "Раскладка готова: $(MAINBOARD_OUT)/top.pdf, bottom.pdf и wires.md. Печатать в масштабе 100%."

# MIDI input monitor (macOS / Linux / Windows), listens to "Bifrost" by default
monitor:
	cargo run --release --quiet --manifest-path $(MIDIMON) --target $(HOST) -- $(ARGS)

flash: build
	@test -n "$(PORT)" || (echo "Донгл не найден. Нажми боковую кнопку (RESET), LED должен пульсировать красным." && exit 1)
	nrfutil nrf5sdk-tools pkg generate \
		--hw-version 52 --sd-req=0x00 \
		--application $(HEX) --application-version 1 \
		$(DFU_PKG)
	nrfutil nrf5sdk-tools dfu usb-serial -pkg $(DFU_PKG) -p $(PORT)

log:
	@test -n "$(LOG_PORT)" || (echo "Донгл с прошивкой не найден. Он воткнут? Прошивка уже залита?" && exit 1)
	@echo "Читаю $(LOG_PORT), выход -- Ctrl+C"
	@stty -f $(LOG_PORT) raw 115200 && cat $(LOG_PORT)

clean:
	cargo clean
	cargo clean --manifest-path $(MIDIMON)
	rm -f $(HEX) $(DFU_PKG)
