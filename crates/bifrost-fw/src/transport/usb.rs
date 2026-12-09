//! USB transport: one composite device with USB-MIDI (1 in, 1 out) and a CDC-ACM serial
//! port for the log.

use bifrost_core::outbox::Link;
use bifrost_core::usb_midi::usb_event;
use embassy_executor::Spawner;
use embassy_futures::select::{select, Either};
use embassy_nrf::usb::vbus_detect::HardwareVbusDetect;
use embassy_nrf::usb::Driver;
use embassy_time::{with_timeout, Duration, Instant, Timer};
use embassy_usb::class::cdc_acm::{self, CdcAcmClass};
use embassy_usb::class::midi::{MidiClass, Receiver, Sender};
use embassy_usb::{Builder, Config, Handler, UsbDevice};
use log::{debug, info};
use static_cell::StaticCell;

use crate::pipeline::USB_PORT;

pub type UsbDriver = Driver<'static, HardwareVbusDetect>;

const MAX_PACKET: usize = 64;
/// A send that does not complete within this time means nobody reads the port.
const SEND_TIMEOUT: Duration = Duration::from_millis(200);
/// After this much time without any send, a heartbeat goes out. If the host stops reading,
/// it is the heartbeat, not a user message, that gets stuck in the endpoint buffer.
const HEARTBEAT_PERIOD: Duration = Duration::from_millis(300);
/// USB-MIDI event with CIN 0 (reserved): macOS drops it, nothing shows up in a monitor.
const HEARTBEAT: [u8; 4] = [0; 4];

/// Builds the USB device and spawns all of its tasks.
pub fn spawn(spawner: Spawner, driver: UsbDriver) {
    static CONFIG_DESC: StaticCell<[u8; 256]> = StaticCell::new();
    static BOS_DESC: StaticCell<[u8; 256]> = StaticCell::new();
    static MSOS_DESC: StaticCell<[u8; 256]> = StaticCell::new();
    static CONTROL_BUF: StaticCell<[u8; 64]> = StaticCell::new();
    static CDC_STATE: StaticCell<cdc_acm::State<'static>> = StaticCell::new();
    static LINK_HANDLER: StaticCell<LinkHandler> = StaticCell::new();

    // pid.codes test VID/PID
    let mut config = Config::new(0x1209, 0x0001);
    config.manufacturer = Some("Bifrost");
    config.product = Some("Bifrost");
    config.serial_number = None;
    config.max_power = 100;
    config.max_packet_size_0 = 64;

    let mut builder = Builder::new(
        driver,
        config,
        CONFIG_DESC.init([0; 256]),
        BOS_DESC.init([0; 256]),
        MSOS_DESC.init([0; 256]),
        CONTROL_BUF.init([0; 64]),
    );
    builder.handler(LINK_HANDLER.init(LinkHandler { configured: false, suspended: false }));

    // CDC first, so the serial port keeps the interface numbers it had before MIDI appeared
    let cdc = CdcAcmClass::new(&mut builder, CDC_STATE.init(cdc_acm::State::new()), MAX_PACKET as u16);
    let midi = MidiClass::new(&mut builder, 1, 1, MAX_PACKET as u16);
    let device = builder.build();
    let (tx, rx) = midi.split();

    spawner.spawn(logger_task(cdc).unwrap());
    spawner.spawn(device_task(device).unwrap());
    spawner.spawn(midi_tx_task(tx).unwrap());
    spawner.spawn(midi_rx_task(rx).unwrap());
}

#[embassy_executor::task]
async fn device_task(mut device: UsbDevice<'static, UsbDriver>) {
    device.run().await
}

/// The logger registers itself globally when this task is first polled.
#[embassy_executor::task]
async fn logger_task(class: CdcAcmClass<'static, UsbDriver>) {
    embassy_usb_logger::with_class!(1024, log::LevelFilter::Info, class).await
}

/// Takes messages from USB_PORT, packs up to 16 events per packet and sends them.
/// Sends a heartbeat after HEARTBEAT_PERIOD of silence. A timed-out send means Stalled:
/// then only heartbeats go out (USB_PORT is not touched) until one succeeds, which means Up.
#[embassy_executor::task]
async fn midi_tx_task(mut tx: Sender<'static, UsbDriver>) {
    let mut buf = [0u8; MAX_PACKET];
    let mut last_send = Instant::now();
    loop {
        if USB_PORT.link() == Link::Stalled {
            Timer::after(HEARTBEAT_PERIOD).await;
            if USB_PORT.link() != Link::Stalled {
                continue;
            }
            match with_timeout(SEND_TIMEOUT, tx.write_packet(&HEARTBEAT)).await {
                Ok(Ok(())) => {
                    last_send = Instant::now();
                    if USB_PORT.link() == Link::Stalled {
                        USB_PORT.set_link(Link::Up);
                        info!("USB-MIDI: хост снова читает");
                    }
                }
                Ok(Err(_)) => tx.wait_connection().await,
                Err(_) => {}
            }
            continue;
        }

        let len = match select(USB_PORT.next(), Timer::at(last_send + HEARTBEAT_PERIOD)).await {
            Either::First(msg) => {
                buf[..4].copy_from_slice(&usb_event(msg));
                let mut len = 4;
                while len < MAX_PACKET {
                    let Some(msg) = USB_PORT.try_next() else { break };
                    buf[len..len + 4].copy_from_slice(&usb_event(msg));
                    len += 4;
                }
                len
            }
            Either::Second(()) => {
                if USB_PORT.link() != Link::Up {
                    // Not configured: nobody to send a heartbeat to
                    last_send = Instant::now();
                    continue;
                }
                buf[..4].copy_from_slice(&HEARTBEAT);
                4
            }
        };

        match with_timeout(SEND_TIMEOUT, tx.write_packet(&buf[..len])).await {
            Ok(Ok(())) => last_send = Instant::now(),
            // Endpoint disabled (reset, unplugged): drop the packet and wait for the host
            Ok(Err(_)) => {
                tx.wait_connection().await;
                last_send = Instant::now();
            }
            // Nobody reads: the messages taken out for this packet are dropped
            Err(_) => {
                if USB_PORT.link() == Link::Up {
                    USB_PORT.set_link(Link::Stalled);
                    info!("USB-MIDI: хост не читает, накопленное сброшено");
                }
            }
        }
    }
}

/// Incoming MIDI from the host is read and dropped, so the host never sees a full endpoint.
#[embassy_executor::task]
async fn midi_rx_task(mut rx: Receiver<'static, UsbDriver>) {
    let mut buf = [0u8; MAX_PACKET];
    loop {
        rx.wait_connection().await;
        while let Ok(n) = rx.read_packet(&mut buf).await {
            debug!("USB-MIDI: принято {} байт, отброшено", n);
        }
    }
}

/// Tracks "configured and not suspended" and maps it onto USB_PORT's link state.
struct LinkHandler {
    configured: bool,
    suspended: bool,
}

impl LinkHandler {
    fn update(&self) {
        if self.configured && !self.suspended {
            // Stalled -> Up only after a successful send, so only Down is lifted here
            if USB_PORT.link() == Link::Down {
                USB_PORT.set_link(Link::Up);
            }
        } else {
            USB_PORT.set_link(Link::Down);
        }
    }
}

impl Handler for LinkHandler {
    fn enabled(&mut self, enabled: bool) {
        if !enabled {
            self.configured = false;
            self.suspended = false;
            self.update();
        }
    }

    fn reset(&mut self) {
        self.configured = false;
        self.suspended = false;
        self.update();
    }

    fn configured(&mut self, configured: bool) {
        self.configured = configured;
        self.update();
    }

    fn suspended(&mut self, suspended: bool) {
        self.suspended = suspended;
        self.update();
    }
}
