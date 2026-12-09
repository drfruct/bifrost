//! The only place where PCA10059 pins and peripherals are listed.
//! The rest of the code receives ready-made drivers through the fields of `Board`.

use embassy_nrf::config::{Config, HfclkSource};
use embassy_nrf::gpio::{Input, Level, Output, OutputDrive, Pull};
use embassy_nrf::{bind_interrupts, peripherals, usb, Peri};

bind_interrupts!(pub struct Irqs {
    USBD => usb::InterruptHandler<peripherals::USBD>;
    CLOCK_POWER => usb::vbus_detect::InterruptHandler;
});

pub struct Board {
    /// USB controller; the USB transport builds its driver from it
    pub usbd: Peri<'static, peripherals::USBD>,
    /// Green LED1 (P0.06, active-low)
    pub led_green: Output<'static>,
    /// Blue channel of LED2 (P1.09, active-low).
    /// On the owner's dongle G and B are swapped compared to the PCA10059 2.1.1 schematic
    /// (which says P1.09 = G, P0.12 = B); verified on hardware 2026-12-09: P1.09 lights blue.
    #[allow(dead_code)] // used by the BLE indicator (Task 6)
    pub led_blue: Output<'static>,
    /// Button SW1 (white, on top) -- P1.06, shorts to ground when pressed
    pub sw1: Input<'static>,
}

pub fn init() -> Board {
    let mut config = Config::default();
    // USB needs an accurate clock from the external 32 MHz crystal
    config.hfclk_source = HfclkSource::ExternalXtal;
    let p = embassy_nrf::init(config);

    Board {
        usbd: p.USBD,
        led_green: Output::new(p.P0_06, Level::High, OutputDrive::Standard),
        led_blue: Output::new(p.P1_09, Level::High, OutputDrive::Standard),
        sw1: Input::new(p.P1_06, Pull::Up),
    }
}
