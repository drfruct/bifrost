#![no_std]
#![no_main]

use embassy_executor::Spawner;
use embassy_nrf::config::{Config, HfclkSource};
use embassy_nrf::gpio::{Input, Level, Output, OutputDrive, Pull};
use embassy_nrf::usb::vbus_detect::HardwareVbusDetect;
use embassy_nrf::usb::Driver;
use embassy_nrf::{bind_interrupts, peripherals, usb};
use embassy_time::{Instant, Timer};
use log::info;

bind_interrupts!(struct Irqs {
    USBD => usb::InterruptHandler<peripherals::USBD>;
    CLOCK_POWER => usb::vbus_detect::InterruptHandler;
});

type UsbDriver = Driver<'static, HardwareVbusDetect>;

/// Лог по USB: донгл появляется в системе как COM-порт (/dev/cu.usbmodem*),
/// всё, что пишем через log::info!/warn!/error!, вылетает туда.
#[embassy_executor::task]
async fn logger_task(driver: UsbDriver) {
    embassy_usb_logger::run!(1024, log::LevelFilter::Info, driver);
}

/// Мигаем зелёным LED1 (P0.06, active-low) раз в секунду и раз в 5 секунд пишем в лог,
/// что прошивка жива.
#[embassy_executor::task]
async fn blink_task(mut led: Output<'static>) {
    let mut ticks: u32 = 0;
    loop {
        led.set_low();
        Timer::after_millis(500).await;
        led.set_high();
        Timer::after_millis(500).await;

        ticks += 1;
        if ticks % 5 == 0 {
            info!("жив, аптайм {} с", Instant::now().as_secs());
        }
    }
}

#[embassy_executor::main]
async fn main(spawner: Spawner) {
    let mut config = Config::default();
    // USB требует точного тактирования от внешнего кварца 32 МГц
    config.hfclk_source = HfclkSource::ExternalXtal;
    let p = embassy_nrf::init(config);

    let driver = Driver::new(p.USBD, Irqs, HardwareVbusDetect::new(Irqs));
    spawner.spawn(logger_task(driver)).unwrap();
    // Отдаём управление, чтобы задача логгера успела стартовать и зарегистрироваться,
    // иначе всё, что залогировано до этого момента, молча пропадёт
    embassy_futures::yield_now().await;

    let led = Output::new(p.P0_06, Level::High, OutputDrive::Standard);
    spawner.spawn(blink_task(led)).unwrap();

    // Кнопка SW1 (белая, сверху) — P1.06, при нажатии замыкает на землю
    let mut button = Input::new(p.P1_06, Pull::Up);
    // Синий светодиод (P0.12, active-low) горит, пока кнопка нажата
    let mut blue = Output::new(p.P0_12, Level::High, OutputDrive::Standard);

    info!("Bifrost запущен, жми SW1");

    let mut presses: u32 = 0;
    loop {
        button.wait_for_low().await;
        Timer::after_millis(20).await; // антидребезг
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

/// Отладчика на донгле нет, поэтому паника = красный LED (P0.08, active-low) и вечный цикл.
#[panic_handler]
fn panic(_info: &core::panic::PanicInfo) -> ! {
    const P0_BASE: usize = 0x5000_0000;
    const OUTCLR: usize = P0_BASE + 0x50C;
    const DIRSET: usize = P0_BASE + 0x518;
    const RED: u32 = 1 << 8;
    cortex_m::interrupt::disable();
    unsafe {
        core::ptr::write_volatile(OUTCLR as *mut u32, RED);
        core::ptr::write_volatile(DIRSET as *mut u32, RED);
    }
    loop {
        cortex_m::asm::wfi();
    }
}
