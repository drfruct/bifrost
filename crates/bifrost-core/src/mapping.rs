//! Control -> MIDI mapping table and the mapper that applies it.


use crate::{ButtonId, EncoderId, InputEvent, MidiMessage, RelativeEncoding, StepDivider};

pub const N_ENCODERS: usize = 3;
pub const ENC_TUNE: EncoderId = EncoderId(0);
pub const ENC_ZOOM: EncoderId = EncoderId(1);
pub const ENC_NOISE: EncoderId = EncoderId(2);
/// The note number equals the button id.
pub const BTN_ZOOM: ButtonId = ButtonId(1);
pub const BTN_NOISE: ButtonId = ButtonId(2);
pub const BTN_SW1: ButtonId = ButtonId(127);

#[derive(Clone, Copy)]
pub struct EncoderMap {
    pub cc: u8,
    pub encoding: RelativeEncoding,
    /// 1..=63; many programs treat any relative value as exactly one step
    pub max_steps_per_msg: u8,
    /// Quadrature edges per MIDI step
    pub edges_per_step: u8,
}

#[derive(Clone, Copy)]
pub struct Mapping {
    pub channel: u8,
    pub encoders: [EncoderMap; N_ENCODERS],
}

const fn encoder(cc: u8) -> EncoderMap {
    EncoderMap { cc, encoding: RelativeEncoding::Offset64, max_steps_per_msg: 1, edges_per_step: 4 }
}

/// Channel 1 (0), CC 16/17/18, Offset64, one step per message, 4 edges per step.
pub const DEFAULT: Mapping = Mapping { channel: 0, encoders: [encoder(16), encoder(17), encoder(18)] };

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Mapped {
    Steps { enc: EncoderId, steps: i32 },
    Message(MidiMessage),
}

pub struct Mapper {
    mapping: Mapping,
    dividers: [StepDivider; N_ENCODERS],
}

impl Mapper {
    pub fn new(mapping: Mapping) -> Self {
        let dividers = core::array::from_fn(|i| StepDivider::new(mapping.encoders[i].edges_per_step));
        Self { mapping, dividers }
    }

    pub fn mapping(&self) -> &Mapping {
        &self.mapping
    }

    /// Encoder: edges -> steps through the divider; None if there are no whole steps yet
    /// or the id is unknown. Button: press -> Note On (velocity 127), release -> Note Off;
    /// the note is `id.0`.
    pub fn process(&mut self, ev: InputEvent) -> Option<Mapped> {
        match ev {
            InputEvent::Encoder { id, delta } => {
                let steps = self.dividers.get_mut(id.0 as usize)?.feed(delta);
                (steps != 0).then_some(Mapped::Steps { enc: id, steps })
            }
            InputEvent::Button { id, pressed } => {
                let ch = self.mapping.channel;
                Some(Mapped::Message(if pressed {
                    MidiMessage::note_on(ch, id.0, 127)
                } else {
                    MidiMessage::note_off(ch, id.0)
                }))
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{InputEvent, MidiMessage, RelativeEncoding};

    #[test]
    fn default_mapping_values() {
        assert_eq!(DEFAULT.channel, 0);
        let ccs: [u8; N_ENCODERS] = core::array::from_fn(|i| DEFAULT.encoders[i].cc);
        assert_eq!(ccs, [16, 17, 18]);
        for e in DEFAULT.encoders.iter() {
            assert_eq!(e.encoding, RelativeEncoding::Offset64);
            assert_eq!(e.max_steps_per_msg, 1);
            assert_eq!(e.edges_per_step, 4);
        }
    }

    #[test]
    fn mapper_divides_edges() {
        let mut m = Mapper::new(DEFAULT);
        assert_eq!(m.process(InputEvent::Encoder { id: ENC_TUNE, delta: 3 }), None);
        assert_eq!(
            m.process(InputEvent::Encoder { id: ENC_TUNE, delta: 5 }),
            Some(Mapped::Steps { enc: ENC_TUNE, steps: 2 })
        );
    }

    #[test]
    fn mapper_unknown_encoder_is_none() {
        let mut m = Mapper::new(DEFAULT);
        assert_eq!(m.process(InputEvent::Encoder { id: EncoderId(9), delta: 100 }), None);
    }

    #[test]
    fn mapper_button_notes() {
        let mut m = Mapper::new(DEFAULT);
        assert_eq!(
            m.process(InputEvent::Button { id: BTN_SW1, pressed: true }),
            Some(Mapped::Message(MidiMessage::note_on(0, 127, 127)))
        );
        assert_eq!(
            m.process(InputEvent::Button { id: BTN_SW1, pressed: false }),
            Some(Mapped::Message(MidiMessage::note_off(0, 127)))
        );
        assert_eq!(
            m.process(InputEvent::Button { id: BTN_ZOOM, pressed: true }),
            Some(Mapped::Message(MidiMessage::note_on(0, 1, 127)))
        );
    }
}
