# Bifrost

Физический USB-контроллер для SDR-приёмников. Аналог WoodBoxRadio Tmate2 / ELAD TM-2.

Прошивка на Rust (bare-metal, no_std) для nRF52840 Dongle (PCA10059).

## Требования

- Rust через **rustup** (не Homebrew-овский `rust`: он не умеет `thumbv7em`). Тулчейн и таргет
  подтянутся сами из `rust-toolchain.toml`. Makefile сам ставит `~/.cargo/bin` первым в PATH.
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

```
make test
```

Прогонит тесты `bifrost-core` на хосте.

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

## Лог по USB

Прошивка видна в системе как COM-порт. Читать:
```
make log
```
Выход -- Ctrl+C. Белая кнопка SW1 пишет в лог нажатия, пока она зажата, горит синий LED.

## Структура

Cargo workspace из двух крейтов: логика без железа отдельно, прошивка отдельно.

```
├── .cargo/config.toml          — target и линкер
├── Cargo.toml                  — workspace, общий [profile.release]
├── Makefile                    — сборка, тесты, прошивка, лог
├── memory.x                    — раскладка памяти (MBR + DFU bootloader)
├── rust-toolchain.toml         — stable + thumbv7em
└── crates/
    ├── bifrost-core/           — логика без железа (no_std), тесты на хосте: make test
    │   └── src/lib.rs
    └── bifrost-fw/             — прошивка (embassy), бинарник bifrost
        ├── build.rs            — показывает линкеру memory.x из корня
        └── src/
            ├── main.rs         — инициализация, запуск задач
            ├── board.rs        — единственное место с пинами и периферией
            ├── indicator.rs    — светодиодная индикация
            └── panic.rs        — паника = красный LED
```

## Раскладка памяти

| Регион      | Адрес                     | Размер |
| ----------- | ------------------------- | ------ |
| MBR         | `0x00000000 - 0x00001000` | 4 KB   |
| Application | `0x00001000 - 0x000E0000` | 892 KB |
| Bootloader  | `0x000E0000 - 0x00100000` | 128 KB |
| MBR RAM     | `0x20000000 - 0x20000008` | 8 B    |
| RAM         | `0x20000008 - 0x20040000` | 256 KB |

Первые 8 байт RAM -- адрес форвардинга прерываний для MBR. Если их затереть, приложение
живёт ровно до первого прерывания (у embassy -- таймер RTC1), потом падает. Плюс включён
`cortex-m-rt/set-vtor`, чтобы VTOR указывал прямо на нашу таблицу векторов.

## Отладка без отладчика

Паника в прошивке -- горит красный LED (P0.08).
