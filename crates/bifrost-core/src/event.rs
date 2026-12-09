//! Input events produced by input tasks; they know nothing about MIDI.


#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct EncoderId(pub u8);

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct ButtonId(pub u8);

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum InputEvent {
    /// `delta` is raw quadrature edges, the sign is the direction
    Encoder { id: EncoderId, delta: i32 },
    Button { id: ButtonId, pressed: bool },
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn event_types_compare() {
        let a = InputEvent::Encoder { id: EncoderId(0), delta: -3 };
        let b = InputEvent::Button { id: ButtonId(127), pressed: true };
        assert_ne!(a, b);
        assert_eq!(a, InputEvent::Encoder { id: EncoderId(0), delta: -3 });
    }
}
