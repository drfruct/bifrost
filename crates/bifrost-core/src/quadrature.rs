//! Software quadrature decoder for mechanical encoders (EC11).


/// Edge value for every (previous, current) pair of AB states, indexed by `(prev << 2) | cur`,
/// where a state is `(a << 1) | b`. Forward direction is AB 00 -> 10 -> 11 -> 01 -> 00.
/// No change and double transitions (both signals changed at once) give 0.
const TRANSITIONS: [i8; 16] = [
    //  to: 00  01  10  11
    0, -1, 1, 0, // from 00
    1, 0, 0, -1, // from 01
    -1, 0, 0, 1, // from 10
    0, 1, -1, 0, // from 11
];

pub struct QuadDecoder {
    /// Previous AB state, `(a << 1) | b`
    prev: u8,
}

impl QuadDecoder {
    pub fn new(a: bool, b: bool) -> Self {
        Self { prev: state(a, b) }
    }

    /// +1 / -1 for one valid edge, 0 if the state did not change
    /// or both signals changed at once (invalid transition).
    /// The new state is remembered in any case, so decoding resumes from it.
    pub fn update(&mut self, a: bool, b: bool) -> i8 {
        let cur = state(a, b);
        let edge = TRANSITIONS[((self.prev << 2) | cur) as usize];
        self.prev = cur;
        edge
    }
}

const fn state(a: bool, b: bool) -> u8 {
    ((a as u8) << 1) | b as u8
}

#[cfg(test)]
mod tests {
    use super::*;

    fn run(start: (bool, bool), seq: &[(bool, bool)]) -> i32 {
        let mut q = QuadDecoder::new(start.0, start.1);
        seq.iter().map(|&(a, b)| q.update(a, b) as i32).sum()
    }

    #[test]
    fn quad_full_cycle_forward() {
        let fwd = [(true, false), (true, true), (false, true), (false, false)];
        assert_eq!(run((false, false), &fwd), 4);
        let rev = [(false, true), (true, true), (true, false), (false, false)];
        assert_eq!(run((false, false), &rev), -4);
    }

    #[test]
    fn quad_no_change_is_zero() {
        let mut q = QuadDecoder::new(true, false);
        assert_eq!(q.update(true, false), 0);
    }

    #[test]
    fn quad_ignores_invalid_double_transition() {
        let mut q = QuadDecoder::new(false, false);
        assert_eq!(q.update(true, true), 0);
        // the decoder now sits at (1,1): the next forward edge is (0,1)
        assert_eq!(q.update(false, true), 1);
    }

    #[test]
    fn quad_bounce_nets_to_zero() {
        let seq = [(true, false), (false, false), (true, false), (false, false)];
        assert_eq!(run((false, false), &seq), 0);
    }
}
