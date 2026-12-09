//! USB-MIDI 1.0 event packets.


use crate::MidiMessage;

/// 4-byte USB-MIDI event, cable 0: [status >> 4, status, data1, data2].
/// For channel voice messages the Code Index Number equals the status high nibble.
pub const fn usb_event(msg: MidiMessage) -> [u8; 4] {
    [msg.status >> 4, msg.status, msg.data1, msg.data2]
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::MidiMessage;

    #[test]
    fn usb_event_bytes() {
        assert_eq!(usb_event(MidiMessage::control_change(0, 16, 65)), [0x0B, 0xB0, 16, 65]);
        assert_eq!(usb_event(MidiMessage::note_on(0, 127, 127))[0], 0x09);
        assert_eq!(usb_event(MidiMessage::note_off(0, 127))[0], 0x08);
    }
}
