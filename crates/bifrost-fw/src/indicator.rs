//! LED indication.

use embassy_nrf::gpio::Output;
use embassy_time::{Instant, Timer};
use log::info;

/// Blink green LED1 once per second and log a heartbeat every 5 seconds.
#[embassy_executor::task]
pub async fn blink_task(mut led: Output<'static>) {
    let mut ticks: u32 = 0;
    loop {
        led.set_low();
        Timer::after_millis(500).await;
        led.set_high();
        Timer::after_millis(500).await;

        ticks += 1;
        if ticks.is_multiple_of(5) {
            info!("жив, аптайм {} с", Instant::now().as_secs());
        }
    }
}
