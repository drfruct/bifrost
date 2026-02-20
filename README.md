# Bifrost

Физический USB-контроллер для SDR-приёмников. Аналог WoodBoxRadio Tmate2 / ELAD TM-2.

Прошивка на Rust (bare-metal, no_std) для nRF52840 Dongle (PCA10059).

## Требования

- Rust + target `thumbv7em-none-eabihf`:
  ```
  rustup target add thumbv7em-none-eabihf
  ```
- `cargo-binutils` для конвертации в HEX:
  ```
  rustup component add llvm-tools
  cargo install cargo-binutils
  ```
- `nrfutil` (нативный, не Python) + подкоманда `nrf5sdk-tools`:
  ```
  brew install --cask nrfutil
  nrfutil install nrf5sdk-tools
  ```

## Сборка

```
make build
```

Соберёт release-бинарник и сконвертирует в `app.hex`.

## Прошивка

1. Перевести донгл в DFU-режим — нажать боковую кнопку (SW1). LED начнёт пульсировать красным.
2. Выполнить:
   ```
   make flash
   ```
   Порт определится автоматически. Если нет — указать вручную:
   ```
   make flash PORT=/dev/tty.usbmodemXXXXX
   ```

После прошивки донгл перезагрузится и зелёный LED (P0.06) начнёт мигать (~1 Гц).

## Структура

```
├── .cargo/config.toml   — target и линкер
├── Cargo.toml            — зависимости
├── Makefile               — сборка и прошивка
├── memory.x               — раскладка памяти (MBR + DFU bootloader)
└── src/main.rs            — код
```

## Раскладка памяти

| Регион      | Адрес                     | Размер |
| ----------- | ------------------------- | ------ |
| MBR         | `0x00000000 - 0x00001000` | 4 KB   |
| Application | `0x00001000 - 0x000E0000` | 892 KB |
| Bootloader  | `0x000E0000 - 0x00100000` | 128 KB |
| RAM         | `0x20000000 - 0x20040000` | 256 KB |
