# Bifrost

Физический USB-контроллер для SDR-приёмников (аналог WoodBoxRadio Tmate2 / ELAD TM-2).
Прошивка на Rust (bare-metal, no_std) для nRF52840 Dongle (PCA10059).

## Куда смотреть в первую очередь
- Архитектура и принятые решения: `docs/superpowers/specs/2026-12-09-bifrost-architecture-design.md`
- План работ, текущее состояние и журнал: `docs/superpowers/plans/2026-12-09-bifrost-midi-controller.md`
- Справка по железу (характеристики, провода, результаты измерений): `docs/hardware/`
- Железо и корпус пульта: спек `docs/superpowers/specs/2026-12-11-bifrost-hardware-prototype-design.md`,
  план `docs/superpowers/plans/2026-12-12-bifrost-hardware-prototype.md`
- Все размеры и координаты панели и корпуса -- только в `cad/params.csv`; шаблон сверления
  и 3D-модели строятся из него
- Работа идёт по одной задаче плана за сессию. Перед началом прочитать раздел плана
  "Как по этому плану работать" и таблицу "Состояние".
- Прошивает донгл и проверяет на железе владелец: собрать, сказать что нажать и что
  должно быть видно, ждать ответа.

## Язык
- Комментарии в коде (Rust, Cargo.toml, Makefile, memory.x) -- на английском.
- Документы (спек, план, README, CLAUDE.md) -- на русском.
- Строки лога и сообщения Makefile -- на русском: их читает владелец, на них ссылаются
  проверки на железе в плане.

## Плата
- nRF52840 Dongle, PCA10059
- LED1 (зелёный) — P0.06, active-low
- LED2 RGB — P0.08 (R), P0.12 (G), P1.09 (B). На этом донгле G и B переставлены относительно
  схемы PCA10059 (там P1.09 = G, P0.12 = B), проверено на железе
- Прошивка через USB DFU бутлоадер (вход в DFU -- боковая кнопка RESET, на плате SW2;
  SW1 -- белая кнопка сверху, P1.06)
- VDD OUT = 3.3 В (замер 2026-12-16). Схема, чертёж и распиновка краевых площадок:
  `docs/hardware/pca10059/`

## Сборка и прошивка
```
make build    # собрать
make test     # тесты bifrost-core и tools/midimon на хосте
make flash    # собрать + прошить (донгл должен быть в DFU-режиме)
make log      # читать USB-лог прошивки
make monitor  # MIDI-монитор (tools/midimon), ARGS='Bifrost 30' -- слушать 30 с
make panel    # шаблон сверления панели и подложка из cad/params.csv
make mainboard # раскладка основной платы 1:1 и таблица проводов
make harness  # платы кнопок 1:1, шлейфы J1-J5, J8, J12, распайка EC11
make schematic # схема всего пульта по IEC 60617 (schemdraw в .venv, ставится сам)
make pack     # всё для печати на бумаге: docs/hardware/print-pack*.pdf
make clean    # почистить
```
- MIDI-вывод агент может проверять сам: запустить `make monitor ARGS='Bifrost 30'` в фоне
  и попросить владельца понажимать/покрутить. Встроенного монитора в macOS нет.

## Стек
- Bare-metal Rust, no_std
- `embassy-nrf` 0.11 + `embassy-executor` 0.10 + `embassy-time` 0.5 (time driver на RTC1)
- Паника = красный LED, отладчика нет (defmt/probe не используются)
- `cortex-m-rt` для entry point
- Память: FLASH с 0x1000 (после MBR), RAM с 0x20000008 (первые 8 байт -- MBR, не трогать!)
- Сборка только rustup-тулчейном: Homebrew rust в PATH раньше и не умеет thumbv7em; Makefile это лечит

## Инструменты
- `cargo-binutils` / `cargo objcopy` — конвертация ELF → HEX
- `nrfutil` (нативный, brew) + `nrf5sdk-tools` — генерация DFU-пакета и прошивка
