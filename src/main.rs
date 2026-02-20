#![no_std]
#![no_main]

use cortex_m_rt::entry;
use embedded_hal::digital::v2::OutputPin;
use nrf52840_hal::gpio::Level;
use panic_halt as _;

#[entry]
fn main() -> ! {
    let peripherals = nrf52840_hal::pac::Peripherals::take().unwrap();
    let port0 = nrf52840_hal::gpio::p0::Parts::new(peripherals.P0);

    // LED1 на PCA10059 (nRF52840 Dongle) — P0.06, active-low
    let mut led = port0.p0_06.into_push_pull_output(Level::High);

    loop {
        led.set_low().unwrap(); // LED ON
        cortex_m::asm::delay(32_000_000); // ~0.5 сек при 64 МГц
        led.set_high().unwrap(); // LED OFF
        cortex_m::asm::delay(32_000_000);
    }
}
