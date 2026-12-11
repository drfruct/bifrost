//! The only place where PCA10059 pins and peripherals are listed.
//! The rest of the code receives ready-made drivers through the fields of `Board`.

use embassy_nrf::config::{Config, HfclkSource};
use embassy_nrf::gpio::{Input, Level, Output, OutputDrive, Pull};
use embassy_nrf::gpiote::{InputChannel, InputChannelPolarity};
use embassy_nrf::ppi::Ppi;
use embassy_nrf::qdec::{self, Qdec, SamplePeriod};
use embassy_nrf::timer::Timer;
use embassy_nrf::{bind_interrupts, peripherals, usb, Peri};

bind_interrupts!(pub struct Irqs {
    USBD => usb::InterruptHandler<peripherals::USBD>;
    CLOCK_POWER => usb::vbus_detect::InterruptHandler;
    QDEC => qdec::InterruptHandler<peripherals::QDEC>;
});

/// Optical tuning encoder: QDEC for exact counting plus a hardware pulse counter on
/// channel A for spin-up (see `input::qdec`).
///
/// Wiring: green wire (encoder channel A) -> P0.13 and, by a jumper, P0.17 (the counter
/// input); white wire (channel B) -> P0.15. The encoder is open collector, internal pull-ups
/// are enough. QDEC gets the pins swapped (A = P0.15, B = P0.13): with the plan's order
/// clockwise gave "-" on the owner's encoder (checked 2026-12-11). If the direction is wrong,
/// swap them here, not the sign in code. Which channel the counter sees does not matter.
///
/// Resources: QDEC, GPIOTE channel 0, PPI channel 0, TIMER1. TIMER0 and the high PPI
/// channels are left for MPSL (Task 6).
pub struct TuneEncoder {
    /// Already sampling; only its accumulators are read, through the PAC
    pub qdec: Qdec<'static>,
    /// Counts rising edges on channel A (fed by PPI, the CPU is not involved)
    pub pulses: Timer<'static>,
    /// Keep the GPIOTE channel and PPI link alive: dropping them disconnects the counter
    _cnt_in: InputChannel<'static>,
    _cnt_ppi: Ppi<'static, peripherals::PPI_CH0, 1, 1>,
}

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
    /// Central optical encoder (tuning)
    pub tune: TuneEncoder,
}

pub fn init() -> Board {
    let mut config = Config::default();
    // USB needs an accurate clock from the external 32 MHz crystal
    config.hfclk_source = HfclkSource::ExternalXtal;
    let p = embassy_nrf::init(config);

    let mut qcfg = qdec::Config::default();
    // Fastest sampling; optics do not bounce, so no debounce filter
    // 128 us; input::qdec::SAMPLE_US must match
    qcfg.period = SamplePeriod::_128us;
    qcfg.debounce = false;
    let qdec = Qdec::new(p.QDEC, Irqs, p.P0_15, p.P0_13, qcfg);

    let pulses = Timer::new_counter(p.TIMER1);
    let cnt_in = InputChannel::new(p.GPIOTE_CH0, p.P0_17, Pull::Up, InputChannelPolarity::LoToHi);
    let mut cnt_ppi = Ppi::new_one_to_one(p.PPI_CH0, cnt_in.event_in(), pulses.task_count());
    cnt_ppi.enable();
    pulses.start();

    Board {
        usbd: p.USBD,
        led_green: Output::new(p.P0_06, Level::High, OutputDrive::Standard),
        led_blue: Output::new(p.P1_09, Level::High, OutputDrive::Standard),
        sw1: Input::new(p.P1_06, Pull::Up),
        tune: TuneEncoder { qdec, pulses, _cnt_in: cnt_in, _cnt_ppi: cnt_ppi },
    }
}
