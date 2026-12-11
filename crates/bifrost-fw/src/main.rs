#![no_std]
#![no_main]

mod board;
mod indicator;
mod input;
mod panic;
mod pipeline;
mod transport;

use bifrost_core::mapping::BTN_SW1;
use embassy_executor::Spawner;
use embassy_nrf::usb::vbus_detect::HardwareVbusDetect;
use embassy_nrf::usb::Driver;
use log::info;

use board::Irqs;

#[embassy_executor::main]
async fn main(spawner: Spawner) {
    let board = board::init();

    let driver = Driver::new(board.usbd, Irqs, HardwareVbusDetect::new(Irqs));
    transport::usb::spawn(spawner, driver);
    // Yield so the logger task can start and register itself,
    // otherwise everything logged before that point is silently lost
    embassy_futures::yield_now().await;

    spawner.spawn(indicator::blink_task(board.led_green).unwrap());
    spawner.spawn(pipeline::mapper_task().unwrap());
    spawner.spawn(input::button::button_task(board.sw1, BTN_SW1).unwrap());
    spawner.spawn(input::qdec::qdec_task(board.tune).unwrap());

    info!("Bifrost запущен: USB-MIDI + лог, SW1 шлёт ноту 127, энкодер шлёт CC 16");
}
