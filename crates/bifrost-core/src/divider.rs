//! Quadrature edges -> whole steps, keeping the signed remainder.


pub struct StepDivider {
    div: i32,
    /// Signed edges not yet turned into a whole step, always in (-div, div)
    rem: i32,
}

impl StepDivider {
    /// `edges_per_step == 0` is treated as 1.
    pub fn new(edges_per_step: u8) -> Self {
        Self { div: edges_per_step.max(1) as i32, rem: 0 }
    }

    /// Returns whole steps; the signed remainder is kept until the next call,
    /// so turning back first eats the remainder instead of losing it.
    pub fn feed(&mut self, edges: i32) -> i32 {
        let acc = self.rem.saturating_add(edges);
        self.rem = acc % self.div;
        acc / self.div
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn divider_basic() {
        let mut d = StepDivider::new(4);
        assert_eq!(d.feed(3), 0);
        assert_eq!(d.feed(1), 1);
        assert_eq!(d.feed(9), 2);
        assert_eq!(d.feed(3), 1);
    }

    #[test]
    fn divider_negative() {
        let mut d = StepDivider::new(4);
        assert_eq!(d.feed(-4), -1);
        assert_eq!(d.feed(-3), 0);
        assert_eq!(d.feed(-1), -1);
    }

    #[test]
    fn divider_carries_remainder_across_direction_change() {
        let mut d = StepDivider::new(4);
        assert_eq!(d.feed(3), 0);
        assert_eq!(d.feed(-3), 0);
        assert_eq!(d.feed(-4), -1);
        assert_eq!(d.feed(4), 1);
    }

    #[test]
    fn divider_zero_div_is_one() {
        assert_eq!(StepDivider::new(0).feed(5), 5);
    }
}
