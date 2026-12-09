# Bifrost

Физический USB-контроллер для SDR-приёмников (аналог WoodBoxRadio Tmate2 / ELAD TM-2).
Прошивка на Rust (bare-metal, no_std) для nRF52840 Dongle (PCA10059).

## Плата
- nRF52840 Dongle, PCA10059
- LED1 (зелёный) — P0.06, active-low
- LED2 RGB — P0.08 (R), P1.09 (G), P0.12 (B)
- Прошивка через USB DFU бутлоадер (боковая кнопка SW1 для входа в DFU)

## Сборка и прошивка
```
make build   # собрать
make flash   # собрать + прошить (донгл должен быть в DFU-режиме)
make clean   # почистить
```

## Стек
- Bare-metal Rust, no_std
- `embassy-nrf` 0.9 + `embassy-executor` 0.9 + `embassy-time` 0.5 (time driver на RTC1)
- Паника = красный LED, отладчика нет (defmt/probe не используются)
- `cortex-m-rt` для entry point
- Память: FLASH с 0x1000 (после MBR), RAM с 0x20000008 (первые 8 байт -- MBR, не трогать!)
- Сборка только rustup-тулчейном: Homebrew rust в PATH раньше и не умеет thumbv7em; Makefile это лечит

## Инструменты
- `cargo-binutils` / `cargo objcopy` — конвертация ELF → HEX
- `nrfutil` (нативный, brew) + `nrf5sdk-tools` — генерация DFU-пакета и прошивка
