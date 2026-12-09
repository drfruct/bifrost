//! Per-transport accumulator: encoder steps are summed, button messages are queued.
//! This is what guarantees that steps are not lost while a transport is busy, and that
//! a transport nobody listens to does not accumulate a backlog.


use crate::mapping::{Mapped, Mapping, N_ENCODERS};
use crate::MidiMessage;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Link {
    /// Not connected: nothing is accumulated
    Down,
    /// Connected and sending
    Up,
    /// Connected, but sends time out (nobody reads): only a one-step probe is kept
    Stalled,
}

pub const BUTTON_QUEUE: usize = 16;

const EMPTY: MidiMessage = MidiMessage { status: 0, data1: 0, data2: 0 };

pub struct Outbox {
    link: Link,
    /// Pending signed steps per encoder
    deltas: [i32; N_ENCODERS],
    /// Ring buffer of button messages
    buttons: [MidiMessage; BUTTON_QUEUE],
    head: usize,
    len: usize,
    /// Encoder to look at first on the next pop (round-robin)
    next_enc: usize,
}

impl Default for Outbox {
    fn default() -> Self {
        Self::new()
    }
}

impl Outbox {
    pub const fn new() -> Self {
        Self {
            link: Link::Down,
            deltas: [0; N_ENCODERS],
            buttons: [EMPTY; BUTTON_QUEUE],
            head: 0,
            len: 0,
            next_enc: 0,
        }
    }

    pub fn link(&self) -> Link {
        self.link
    }

    /// Down: everything is cleared. Stalled: buttons are cleared, each delta is clamped
    /// to -1..=1, so that a lone Note On/Off cannot arrive after recovery.
    pub fn set_link(&mut self, link: Link) {
        self.link = link;
        match link {
            Link::Up => {}
            Link::Down => {
                self.clear_buttons();
                self.deltas = [0; N_ENCODERS];
            }
            Link::Stalled => {
                self.clear_buttons();
                for d in self.deltas.iter_mut() {
                    *d = d.signum();
                }
            }
        }
    }

    /// Down: ignored. Stalled: Message is ignored, Steps keep only the sign of the last turn
    /// (-1..=1). Up: Steps are summed, Message is queued; on overflow the oldest is dropped.
    pub fn push(&mut self, m: Mapped) {
        match (self.link, m) {
            (Link::Down, _) => {}
            (Link::Stalled, Mapped::Message(_)) => {}
            (Link::Stalled, Mapped::Steps { enc, steps }) => {
                if let Some(d) = self.deltas.get_mut(enc.0 as usize) {
                    if steps != 0 {
                        *d = steps.signum();
                    }
                }
            }
            (Link::Up, Mapped::Steps { enc, steps }) => {
                if let Some(d) = self.deltas.get_mut(enc.0 as usize) {
                    *d = d.saturating_add(steps);
                }
            }
            (Link::Up, Mapped::Message(msg)) => self.enqueue(msg),
        }
    }

    pub fn is_empty(&self) -> bool {
        self.len == 0 && self.deltas.iter().all(|&d| d == 0)
    }

    /// Buttons first (FIFO), then encoders round-robin. For an encoder emits one CC carrying
    /// min(|delta|, max_steps_per_msg) steps and reduces the delta by that amount.
    pub fn pop(&mut self, mapping: &Mapping) -> Option<MidiMessage> {
        if self.len > 0 {
            let msg = self.buttons[self.head];
            self.head = (self.head + 1) % BUTTON_QUEUE;
            self.len -= 1;
            return Some(msg);
        }
        for k in 0..N_ENCODERS {
            let i = (self.next_enc + k) % N_ENCODERS;
            let delta = self.deltas[i];
            if delta == 0 {
                continue;
            }
            let map = &mapping.encoders[i];
            let max = map.max_steps_per_msg.clamp(1, 63) as i32;
            let steps = delta.clamp(-max, max);
            self.deltas[i] -= steps;
            self.next_enc = (i + 1) % N_ENCODERS;
            // steps is non-zero and within -63..=63, so encode always returns Some
            let value = map.encoding.encode(steps)?;
            return Some(MidiMessage::control_change(mapping.channel, map.cc, value));
        }
        None
    }

    fn enqueue(&mut self, msg: MidiMessage) {
        if self.len == BUTTON_QUEUE {
            // drop the oldest
            self.head = (self.head + 1) % BUTTON_QUEUE;
            self.len -= 1;
        }
        self.buttons[(self.head + self.len) % BUTTON_QUEUE] = msg;
        self.len += 1;
    }

    fn clear_buttons(&mut self) {
        self.head = 0;
        self.len = 0;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::mapping::{Mapped, DEFAULT, ENC_TUNE, ENC_ZOOM};
    use crate::MidiMessage;

    fn steps(enc: crate::EncoderId, steps: i32) -> Mapped {
        Mapped::Steps { enc, steps }
    }

    fn up() -> Outbox {
        let mut o = Outbox::new();
        o.set_link(Link::Up);
        o
    }

    #[test]
    fn outbox_down_ignores_push() {
        let mut o = Outbox::new();
        assert_eq!(o.link(), Link::Down);
        o.push(steps(ENC_TUNE, 5));
        assert!(o.is_empty());
    }

    #[test]
    fn outbox_splits_backlog_into_unit_messages() {
        let mut o = up();
        o.push(steps(ENC_TUNE, 3));
        o.push(steps(ENC_TUNE, 2));
        for _ in 0..5 {
            assert_eq!(o.pop(&DEFAULT), Some(MidiMessage::control_change(0, 16, 65)));
        }
        assert_eq!(o.pop(&DEFAULT), None);
    }

    #[test]
    fn outbox_opposite_turns_cancel() {
        let mut o = up();
        o.push(steps(ENC_TUNE, 3));
        o.push(steps(ENC_TUNE, -3));
        assert!(o.is_empty());
    }

    #[test]
    fn outbox_respects_max_steps() {
        let mut mapping = DEFAULT;
        mapping.encoders[0].max_steps_per_msg = 63;
        let mut o = up();
        o.push(steps(ENC_TUNE, 100));
        assert_eq!(o.pop(&mapping), Some(MidiMessage::control_change(0, 16, 127)));
        assert_eq!(o.pop(&mapping), Some(MidiMessage::control_change(0, 16, 101)));
        assert_eq!(o.pop(&mapping), None);
    }

    #[test]
    fn outbox_round_robin() {
        let mut o = up();
        o.push(steps(ENC_TUNE, 2));
        o.push(steps(ENC_ZOOM, -2));
        let got: [(u8, u8); 4] = core::array::from_fn(|_| {
            let m = o.pop(&DEFAULT).unwrap();
            (m.data1, m.data2)
        });
        assert_eq!(got, [(16, 65), (17, 63), (16, 65), (17, 63)]);
        assert_eq!(o.pop(&DEFAULT), None);
    }

    #[test]
    fn outbox_buttons_before_encoders() {
        let mut o = up();
        o.push(steps(ENC_TUNE, 1));
        o.push(Mapped::Message(MidiMessage::note_on(0, 127, 127)));
        assert_eq!(o.pop(&DEFAULT), Some(MidiMessage::note_on(0, 127, 127)));
        assert_eq!(o.pop(&DEFAULT), Some(MidiMessage::control_change(0, 16, 65)));
    }

    #[test]
    fn outbox_button_overflow_drops_oldest() {
        let mut o = up();
        for note in 0..(BUTTON_QUEUE as u8 + 1) {
            o.push(Mapped::Message(MidiMessage::note_on(0, note, 127)));
        }
        for note in 1..(BUTTON_QUEUE as u8 + 1) {
            assert_eq!(o.pop(&DEFAULT), Some(MidiMessage::note_on(0, note, 127)));
        }
        assert_eq!(o.pop(&DEFAULT), None);
    }

    #[test]
    fn link_down_clears_buttons() {
        let mut o = up();
        o.push(Mapped::Message(MidiMessage::note_on(0, 127, 127)));
        o.push(steps(ENC_TUNE, 5));
        o.set_link(Link::Down);
        o.set_link(Link::Up);
        assert!(o.is_empty());
    }

    #[test]
    fn stalled_outbox_keeps_only_a_probe() {
        let mut o = up();
        o.push(steps(ENC_TUNE, 50));
        o.push(Mapped::Message(MidiMessage::note_on(0, 127, 127)));
        o.set_link(Link::Stalled);
        o.push(steps(ENC_TUNE, 500));
        o.push(Mapped::Message(MidiMessage::note_off(0, 127)));
        assert_eq!(o.pop(&DEFAULT), Some(MidiMessage::control_change(0, 16, 65)));
        assert_eq!(o.pop(&DEFAULT), None);
    }

    #[test]
    fn stalled_probe_follows_last_direction() {
        let mut o = up();
        o.set_link(Link::Stalled);
        o.push(steps(ENC_TUNE, 5));
        o.push(steps(ENC_TUNE, -2));
        assert_eq!(o.pop(&DEFAULT), Some(MidiMessage::control_change(0, 16, 63)));
        assert_eq!(o.pop(&DEFAULT), None);
    }
}
