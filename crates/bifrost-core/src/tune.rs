//! Tuning knob: fuses the QDEC report with a hardware pulse counter on channel A.
//!
//! While QDEC keeps up its signed edge count is exact. Once it cannot, its accumulator is
//! garbage, so the magnitude comes from the pulse counter (4 edges per pulse) and the sign
//! from the last direction QDEC was sure about: the knob cannot reverse without passing
//! through low speed.
//!
//! "Cannot keep up" is either of:
//! - `ACCDBL > 0`: QDEC saw both signals change between two samples;
//! - the counter saw more edges than QDEC took samples in the window. `ACCDBL` alone is not
//!   enough: at 3 edges per sample the change looks like one valid step backwards, so ACC
//!   runs with the wrong sign and no double transition is reported (aliasing). Found on
//!   hardware, Task 5.

/// Edges per pulse of one channel (rising + falling on A and on B).
const EDGES_PER_PULSE: i32 = 4;

#[derive(Default)]
pub struct TuneFusion {
    /// Sign of the last non-zero exact report: -1, 0 (unknown yet) or 1
    last_dir: i32,
}

/// What one window produced.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct TuneReport {
    /// Signed quadrature edges
    pub edges: i32,
    /// True if the window was counted by the pulse counter (spin-up mode)
    pub spin: bool,
}

impl TuneFusion {
    pub const fn new() -> Self {
        Self { last_dir: 0 }
    }

    /// One sampling window: `acc` = signed valid transitions from QDEC, `dbl` = double
    /// transitions QDEC detected, `pulses` = rising edges on channel A counted by hardware,
    /// `samples` = QDEC samples taken in the window (its length / sample period): at most
    /// that many valid transitions can be seen.
    pub fn update(&mut self, acc: i32, dbl: u32, pulses: u32, samples: u32) -> TuneReport {
        let too_fast = u64::from(pulses) * EDGES_PER_PULSE as u64 > u64::from(samples);
        if dbl == 0 && !too_fast {
            if acc != 0 {
                self.last_dir = acc.signum();
            }
            return TuneReport { edges: acc, spin: false };
        }
        let magnitude = i32::try_from(pulses).unwrap_or(i32::MAX).saturating_mul(EDGES_PER_PULSE);
        TuneReport { edges: magnitude * self.last_dir, spin: true }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exact_mode_passes_acc_through() {
        let mut t = TuneFusion::new();
        assert_eq!(t.update(5, 0, 1, 15), TuneReport { edges: 5, spin: false });
        assert_eq!(t.update(-3, 0, 0, 15), TuneReport { edges: -3, spin: false });
        assert_eq!(t.update(0, 0, 0, 15), TuneReport { edges: 0, spin: false });
    }

    #[test]
    fn exact_mode_ignores_pulse_jitter() {
        // A flickering on an edge counts pulses, but QDEC nets to zero
        let mut t = TuneFusion::new();
        assert_eq!(t.update(0, 0, 3, 15), TuneReport { edges: 0, spin: false });
    }

    #[test]
    fn spin_mode_uses_pulses_with_last_direction() {
        let mut t = TuneFusion::new();
        t.update(4, 0, 1, 15);
        // ACC is garbage (even negative) while doubles are seen
        assert_eq!(t.update(-7, 2, 10, 15), TuneReport { edges: 40, spin: true });

        t.update(-4, 0, 1, 15);
        assert_eq!(t.update(9, 1, 25, 15), TuneReport { edges: -100, spin: true });
    }

    #[test]
    fn spin_mode_keeps_direction_across_windows() {
        let mut t = TuneFusion::new();
        t.update(-2, 0, 0, 15);
        for _ in 0..5 {
            assert_eq!(t.update(3, 4, 8, 15), TuneReport { edges: -32, spin: true });
        }
        // Zero ACC in an exact window does not forget the direction
        t.update(0, 0, 0, 15);
        assert_eq!(t.update(1, 1, 2, 15), TuneReport { edges: -8, spin: true });
    }

    #[test]
    fn spin_without_known_direction_is_dropped() {
        let mut t = TuneFusion::new();
        assert_eq!(t.update(6, 3, 12, 15), TuneReport { edges: 0, spin: true });
    }

    #[test]
    fn aliased_window_is_counted_as_spin() {
        // 3 edges per sample look like one valid step backwards: ACCDBL stays 0 and ACC
        // has the wrong sign. 10 pulses = 40 edges in a 15-sample window cannot be exact.
        let mut t = TuneFusion::new();
        t.update(4, 0, 1, 15);
        assert_eq!(t.update(-13, 0, 10, 15), TuneReport { edges: 40, spin: true });
        // The aliased ACC must not flip the remembered direction
        assert_eq!(t.update(-5, 0, 6, 15), TuneReport { edges: 24, spin: true });
    }

    #[test]
    fn pulse_threshold_boundary() {
        let mut t = TuneFusion::new();
        // 3 pulses = 12 edges <= 15 samples: QDEC can still keep up
        assert_eq!(t.update(12, 0, 3, 15), TuneReport { edges: 12, spin: false });
        // 4 pulses = 16 edges > 15 samples: it cannot
        assert_eq!(t.update(-2, 0, 4, 15), TuneReport { edges: 16, spin: true });
    }

    #[test]
    fn threshold_follows_window_length() {
        let mut t = TuneFusion::new();
        t.update(1, 0, 0, 15);
        // A short catch-up window (5 samples) cannot hold 8 valid edges
        assert_eq!(t.update(-3, 0, 2, 5), TuneReport { edges: 8, spin: true });
        // A long late window (30 samples) can hold 24
        assert_eq!(t.update(-24, 0, 6, 30), TuneReport { edges: -24, spin: false });
    }

    #[test]
    fn huge_pulse_count_saturates() {
        let mut t = TuneFusion::new();
        t.update(1, 0, 0, 15);
        assert_eq!(t.update(0, 1, u32::MAX, 15), TuneReport { edges: i32::MAX, spin: true });
    }
}
