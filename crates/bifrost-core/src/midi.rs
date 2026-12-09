//! Three-byte channel voice MIDI messages. Channel is 0..=15 ("channel 1" = 0).


#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct MidiMessage {
    pub status: u8,
    pub data1: u8,
    pub data2: u8,
}

impl MidiMessage {
    const fn channel_voice(kind: u8, channel: u8, data1: u8, data2: u8) -> Self {
        Self { status: kind | (channel & 0x0F), data1: data1 & 0x7F, data2: data2 & 0x7F }
    }

    pub const fn control_change(channel: u8, cc: u8, value: u8) -> Self {
        Self::channel_voice(0xB0, channel, cc, value)
    }

    pub const fn note_on(channel: u8, note: u8, velocity: u8) -> Self {
        Self::channel_voice(0x90, channel, note, velocity)
    }

    /// Note Off with velocity 0.
    pub const fn note_off(channel: u8, note: u8) -> Self {
        Self::channel_voice(0x80, channel, note, 0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn m(status: u8, data1: u8, data2: u8) -> MidiMessage {
        MidiMessage { status, data1, data2 }
    }

    #[test]
    fn midi_constructors() {
        assert_eq!(MidiMessage::control_change(0, 16, 65), m(0xB0, 16, 65));
        assert_eq!(MidiMessage::note_on(0, 127, 127), m(0x90, 127, 127));
        assert_eq!(MidiMessage::note_off(0, 127), m(0x80, 127, 0));
        assert_eq!(MidiMessage::control_change(15, 16, 65).status, 0xBF);
        assert_eq!(MidiMessage::control_change(0, 0x90, 0xFF), m(0xB0, 0x10, 0x7F));
    }
}
