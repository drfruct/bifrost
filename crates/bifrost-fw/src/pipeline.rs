//! Event pipeline: input tasks -> EVENTS -> mapper -> one Outbox per transport.

use core::cell::RefCell;

use bifrost_core::mapping::{Mapped, Mapper, Mapping, DEFAULT};
use bifrost_core::outbox::{Link, Outbox};
use bifrost_core::{InputEvent, MidiMessage};
use embassy_sync::blocking_mutex::raw::CriticalSectionRawMutex;
use embassy_sync::blocking_mutex::Mutex;
use embassy_sync::channel::Channel;
use embassy_sync::signal::Signal;

/// The mapping used by the mapper and by every port when it turns deltas into CCs.
const MAPPING: Mapping = DEFAULT;

/// Event queue fed by input tasks. Input tasks must not block on it for long.
pub static EVENTS: Channel<CriticalSectionRawMutex, InputEvent, 32> = Channel::new();

/// Output side of one transport.
pub struct Port {
    outbox: Mutex<CriticalSectionRawMutex, RefCell<Outbox>>,
    /// Raised when something was pushed; one waiter (the transport's sender task)
    ready: Signal<CriticalSectionRawMutex, ()>,
}

impl Port {
    const fn new() -> Self {
        Self { outbox: Mutex::new(RefCell::new(Outbox::new())), ready: Signal::new() }
    }

    pub fn set_link(&self, link: Link) {
        self.outbox.lock(|o| o.borrow_mut().set_link(link));
    }

    pub fn link(&self) -> Link {
        self.outbox.lock(|o| o.borrow().link())
    }

    /// Waits until there is something to send and returns the next message.
    /// Cancel-safe: a message is taken out only in the same poll that returns it.
    pub async fn next(&self) -> MidiMessage {
        loop {
            if let Some(msg) = self.try_next() {
                return msg;
            }
            self.ready.wait().await;
        }
    }

    /// Non-blocking: used to top up a packet with messages that are already pending.
    pub fn try_next(&self) -> Option<MidiMessage> {
        self.outbox.lock(|o| o.borrow_mut().pop(&MAPPING))
    }

    fn push(&self, m: Mapped) {
        let has_data = self.outbox.lock(|o| {
            let mut o = o.borrow_mut();
            o.push(m);
            !o.is_empty()
        });
        if has_data {
            self.ready.signal(());
        }
    }
}

pub static USB_PORT: Port = Port::new();
/// Stays in Link::Down until the BLE transport exists (Task 6).
pub static BLE_PORT: Port = Port::new();

/// Reads EVENTS, runs them through the mapper and pushes the result to both ports.
#[embassy_executor::task]
pub async fn mapper_task() {
    let mut mapper = Mapper::new(MAPPING);
    loop {
        let ev = EVENTS.receive().await;
        if let Some(m) = mapper.process(ev) {
            USB_PORT.push(m);
            BLE_PORT.push(m);
        }
    }
}
