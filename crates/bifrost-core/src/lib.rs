//! Hardware-independent Bifrost logic: builds as no_std and is tested on the host.
#![cfg_attr(not(test), no_std)]

pub mod divider;
pub mod event;
pub mod midi;
pub mod quadrature;
pub mod relative;

pub use divider::StepDivider;
pub use event::{ButtonId, EncoderId, InputEvent};
pub use midi::MidiMessage;
pub use quadrature::QuadDecoder;
pub use relative::RelativeEncoding;

pub mod ble_midi;
pub mod mapping;
pub mod outbox;
pub mod tune;
pub mod usb_midi;
