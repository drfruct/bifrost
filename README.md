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
Выход -- Ctrl+C. В логе раз в 5 с идёт "жив", белая кнопка SW1 пишет нажатия и отпускания.

## MIDI

Донгл -- обычный class-compliant USB-MIDI девайс "Bifrost" (драйвер не нужен), рядом с ним
тот же COM-порт для лога. VID/PID тестовые: `0x1209` / `0x0001` (pid.codes).

Всё идёт по каналу 1.

| Орган управления        | Сообщение     | Значения                                 |
| ----------------------- | ------------- | ---------------------------------------- |
| Центральный энкодер     | CC 16         | 65 = шаг по часовой, 63 = против         |
| Энкодер zoom            | CC 17         | 65 / 63                                  |
| Энкодер шумодава        | CC 18         | 65 / 63                                  |
| Кнопка на оси zoom      | Note 1        | Note On velocity 127 / Note Off          |
| Кнопка на оси шумодава  | Note 2        | Note On velocity 127 / Note Off          |
| SW1 на донгле           | Note 127      | Note On velocity 127 / Note Off          |

Энкодеры шлют относительные CC в смещённом кодировании (как Arturia BeatStep): одно
сообщение = один шаг. Энкодеры пока не подключены, работает только SW1.

Посмотреть, что прилетает:
- macOS: "Audio MIDI Setup" -> окно "MIDI Studio" -- там должно быть устройство "Bifrost".
  Входящие сообщения встроенные средства macOS не показывают.
- Свой монитор из `tools/midimon` (macOS, Linux, Windows):
  ```
  make monitor                    # слушать Bifrost, выход -- Ctrl+C
  make monitor ARGS='Bifrost 60'  # слушать 60 с
  make monitor ARGS='""'          # слушать все MIDI-входы
  ```
  На Linux для сборки нужен пакет `libasound2-dev` (ALSA).
- Или любой MIDI-монитор, например MIDI Monitor (snoize).

Пока ни одна программа не слушает вход, macOS не вычитывает USB-MIDI. Прошивка это
замечает и ничего не копит; после открытия программы приходят только новые сообщения.

## Структура

Cargo workspace из двух крейтов (логика без железа отдельно, прошивка отдельно) и
хостовые утилиты в `tools/`.

```
├── .cargo/config.toml          — target и линкер
├── Cargo.toml                  — workspace, общий [profile.release]
├── Makefile                    — сборка, тесты, прошивка, лог, монитор
├── memory.x                    — раскладка памяти (MBR + DFU bootloader)
├── rust-toolchain.toml         — stable + thumbv7em
├── crates/
│   ├── bifrost-core/           — логика без железа (no_std), тесты на хосте: make test
│   │   └── src/                — события, квадратура, делитель, MIDI, маппинг, накопитель
│   └── bifrost-fw/             — прошивка (embassy), бинарник bifrost
│       ├── build.rs            — показывает линкеру memory.x из корня
│       └── src/
│           ├── main.rs         — инициализация, запуск задач
│           ├── board.rs        — единственное место с пинами и периферией
│           ├── pipeline.rs     — очередь событий, mapper, накопители по транспортам
│           ├── input/          — кнопки (дальше энкодеры)
│           ├── transport/      — USB: MIDI + лог (дальше BLE)
│           ├── indicator.rs    — светодиодная индикация
│           └── panic.rs        — паника = красный LED
└── tools/
    └── midimon/                — MIDI-монитор для хоста (midir), make monitor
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
