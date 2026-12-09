#![no_std]
#![no_main]

mod board;
mod indicator;
mod panic;

use embassy_executor::Spawner;
use embassy_nrf::usb::vbus_detect::HardwareVbusDetect;
use embassy_nrf::usb::Driver;
use embassy_time::{Instant, Timer};
use log::info;

use board::Irqs;

type UsbDriver = Driver<'static, HardwareVbusDetect>;

/// USB log: the dongle shows up as a serial port (/dev/cu.usbmodem*),
/// everything written via log::info!/warn!/error! goes there.
#[embassy_executor::task]
async fn logger_task(driver: UsbDriver) {
    embassy_usb_logger::run!(1024, log::LevelFilter::Info, driver);
}

#[embassy_executor::main]
async fn main(spawner: Spawner) {
    let board = board::init();

    let driver = Driver::new(board.usbd, Irqs, HardwareVbusDetect::new(Irqs));
    spawner.spawn(logger_task(driver).unwrap());
    // Yield so the logger task can start and register itself,
    // otherwise everything logged before that point is silently lost
    embassy_futures::yield_now().await;

    spawner.spawn(indicator::blink_task(board.led_green).unwrap());

    let mut button = board.sw1;
    // The blue LED is lit while the button is held
    let mut blue = board.led_blue;

    info!("Bifrost запущен, жми SW1");

    let mut presses: u32 = 0;
    loop {
        button.wait_for_low().await;
        Timer::after_millis(20).await; // debounce
        if button.is_high() {
            continue;
        }

        let pressed_at = Instant::now();
        presses += 1;
        blue.set_low();
        info!("SW1 нажата (#{})", presses);

        button.wait_for_high().await;
        Timer::after_millis(20).await;
        blue.set_high();
        info!("SW1 отпущена, держал {} мс", pressed_at.elapsed().as_millis());
    }
}
