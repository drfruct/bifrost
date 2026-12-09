#![no_std]
#![no_main]

use embassy_executor::Spawner;
use embassy_nrf::gpio::{Level, Output, OutputDrive};
use embassy_time::Timer;

#[embassy_executor::main]
async fn main(_spawner: Spawner) {
    let p = embassy_nrf::init(Default::default());

    // LED1 (зелёный) на PCA10059 — P0.06, active-low
    let mut led = Output::new(p.P0_06, Level::High, OutputDrive::Standard);

    loop {
        led.set_low(); // ON
        Timer::after_millis(1500).await;
        led.set_high(); // OFF
        Timer::after_millis(500).await;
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
