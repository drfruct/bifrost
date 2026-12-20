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
# Python tools that need packages (tools/schematic) run from a local venv; the rest use system python3
VENV     = .venv
PY       = $(VENV)/bin/python
# Stamp of an installed venv; touching .venv/bin/python itself would follow the symlink and
# hit the system interpreter
VENV_OK  = $(VENV)/.installed

.PHONY: build flash log test monitor panel mainboard harness schematic pack clean

$(VENV_OK): requirements.txt
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install -q --disable-pip-version-check -r requirements.txt
	touch $@

build:
	cargo build --release -p bifrost-fw
	cargo objcopy --release -p bifrost-fw --bin bifrost -- -O ihex $(HEX)
	cargo size --release -p bifrost-fw --bin bifrost

# Hardware-independent logic tests run on the host, not on thumbv7em from .cargo/config.toml
test: $(VENV_OK)
	cargo test -p bifrost-core --target $(HOST)
	cargo test --manifest-path $(MIDIMON) --target $(HOST)
	python3 -m unittest discover -s tools/panel
	python3 -m unittest discover -s tools/mainboard
	python3 -m unittest discover -s tools/harness
	$(PY) -m unittest discover -s tools/schematic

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
	python3 tools/mainboard/schematic.py cad/params.csv $(MAINBOARD_OUT)
	rsvg-convert -f pdf $(MAINBOARD_OUT)/nets.svg -o $(MAINBOARD_OUT)/nets.pdf
	rsvg-convert -f pdf $(MAINBOARD_OUT)/schematic-[0-9].svg -o $(MAINBOARD_OUT)/schematic-sheets.pdf
	rsvg-convert -f pdf $(MAINBOARD_OUT)/bottom-[0-9][0-9].svg -o $(MAINBOARD_OUT)/bottom-sheets.pdf
	@echo "Раскладка готова: $(MAINBOARD_OUT)/top.pdf, schematic-sheets.pdf (схема по листам), nets.pdf (карта цепей), bottom-sheets.pdf (монтаж по листам), wires.md. Печатать в масштабе 100%."

# Button boards 1:1, harness tables J1-J8 and the encoder wiring from cad/params.csv
HARNESS_OUT = docs/hardware/harness
harness:
	python3 tools/harness/harness.py cad/params.csv $(HARNESS_OUT)
	rsvg-convert -f pdf $(HARNESS_OUT)/buttons-top.svg -o $(HARNESS_OUT)/buttons-top.pdf
	rsvg-convert -f pdf $(HARNESS_OUT)/buttons-bottom.svg -o $(HARNESS_OUT)/buttons-bottom.pdf
	rsvg-convert -f pdf $(HARNESS_OUT)/encoder.svg -o $(HARNESS_OUT)/encoder.pdf
	rsvg-convert -f pdf $(HARNESS_OUT)/encoders.svg -o $(HARNESS_OUT)/encoders.pdf
	@echo "Платы кнопок и шлейфы готовы: $(HARNESS_OUT)/. Платы печатать в масштабе 100%."

# Circuit diagram of the whole controller to IEC 60617, A4 landscape sheets
SCHEMATIC_OUT = docs/hardware/schematic
schematic: $(VENV_OK)
	$(PY) tools/schematic/schematic.py $(SCHEMATIC_OUT)
	rsvg-convert -f pdf $(SCHEMATIC_OUT)/sheet-[0-9].svg -o $(SCHEMATIC_OUT)/schematic.pdf
	@echo "Схема по IEC 60617 готова: $(SCHEMATIC_OUT)/schematic.pdf (A4 альбомом)."

# Everything to print on paper, one PDF per case variant, every sheet on A4 at 1:1
PACK = docs/hardware/print-pack.pdf
PACK_SHEET = docs/hardware/print-pack-sheet.pdf
pack: panel mainboard harness schematic
	mkdir -p target/pack
	rsvg-convert -f pdf --page-width 210mm --page-height 297mm --left 15mm --top 15mm \
		$(MAINBOARD_OUT)/top.svg -o target/pack/1.pdf
	# IEC sheets are full A4 pages with their own margins: no offset
	rsvg-convert -f pdf --page-width 297mm --page-height 210mm --left 0mm --top 0mm \
		$(SCHEMATIC_OUT)/sheet-[0-9].svg -o target/pack/2-iec.pdf
	rsvg-convert -f pdf --page-width 297mm --page-height 210mm --left 5mm --top 5mm \
		$(MAINBOARD_OUT)/schematic-[0-9].svg $(MAINBOARD_OUT)/nets.svg -o target/pack/2.pdf
	rsvg-convert -f pdf --page-width 210mm --page-height 297mm --left 15mm --top 15mm \
		$(MAINBOARD_OUT)/bottom-pair-*.svg \
		$(HARNESS_OUT)/buttons-top.svg $(HARNESS_OUT)/buttons-bottom.svg $(HARNESS_OUT)/encoder.svg \
		$(HARNESS_OUT)/encoders.svg -o target/pack/3.pdf
	pdfunite target/pack/1.pdf target/pack/2-iec.pdf target/pack/2.pdf target/pack/3.pdf $(PACK)
	rsvg-convert -f pdf --page-width 297mm --page-height 210mm --left 28mm --top 35mm \
		$(PANEL_OUT)/drill-template.svg $(PANEL_OUT)/labels.svg -o $(PACK_SHEET)
	@echo "Пакет печати: $(PACK) (23 листа A4), для листового корпуса ещё $(PACK_SHEET) (2 листа A4 альбомом). Масштаб 100%."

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
