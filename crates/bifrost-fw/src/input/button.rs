//! Push button -> InputEvent::Button.

use bifrost_core::{ButtonId, InputEvent};
use embassy_nrf::gpio::Input;
use embassy_time::Timer;
use log::info;

use crate::pipeline::EVENTS;

const DEBOUNCE_MS: u64 = 20;

/// Button that shorts the pin to ground (pull-up enabled). Debounced; every change is sent
/// to EVENTS.
#[embassy_executor::task(pool_size = 3)]
pub async fn button_task(mut pin: Input<'static>, id: ButtonId) {
    loop {
        pin.wait_for_low().await;
        Timer::after_millis(DEBOUNCE_MS).await;
        if pin.is_high() {
            continue;
        }
        info!("кнопка {} нажата", id.0);
        EVENTS.send(InputEvent::Button { id, pressed: true }).await;

        pin.wait_for_high().await;
        Timer::after_millis(DEBOUNCE_MS).await;
        info!("кнопка {} отпущена", id.0);
        EVENTS.send(InputEvent::Button { id, pressed: false }).await;
    }
}
