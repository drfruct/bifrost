//! Relative CC encodings for endless encoders.


#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum RelativeEncoding {
    /// 64 + n: +1 = 65, -1 = 63 (Arturia BeatStep default)
    Offset64,
    /// n as a 7-bit two's complement: +1 = 1, -1 = 127
    TwosComplement,
    /// bit 6 is the sign, bits 0..5 the magnitude: +1 = 1, -1 = 65
    SignMagnitude,
}

impl RelativeEncoding {
    /// `steps` is clamped to -63..=63; returns None for 0.
    pub const fn encode(self, steps: i32) -> Option<u8> {
        if steps == 0 {
            return None;
        }
        let s = if steps > 63 {
            63
        } else if steps < -63 {
            -63
        } else {
            steps
        };
        let value = match self {
            RelativeEncoding::Offset64 => (64 + s) as u8,
            RelativeEncoding::TwosComplement => (s & 0x7F) as u8,
            RelativeEncoding::SignMagnitude => {
                if s > 0 {
                    s as u8
                } else {
                    0x40 | (-s) as u8
                }
            }
        };
        Some(value)
    }
}

#[cfg(test)]
mod tests {
    use super::RelativeEncoding::*;

    #[test]
    fn relative_offset64() {
        assert_eq!(Offset64.encode(1), Some(65));
        assert_eq!(Offset64.encode(-1), Some(63));
        assert_eq!(Offset64.encode(63), Some(127));
        assert_eq!(Offset64.encode(-63), Some(1));
        assert_eq!(Offset64.encode(0), None);
        assert_eq!(Offset64.encode(200), Some(127));
    }

    #[test]
    fn relative_twos_complement() {
        assert_eq!(TwosComplement.encode(1), Some(1));
        assert_eq!(TwosComplement.encode(63), Some(63));
        assert_eq!(TwosComplement.encode(-1), Some(127));
        assert_eq!(TwosComplement.encode(-63), Some(65));
    }

    #[test]
    fn relative_sign_magnitude() {
        assert_eq!(SignMagnitude.encode(1), Some(1));
        assert_eq!(SignMagnitude.encode(63), Some(63));
        assert_eq!(SignMagnitude.encode(-1), Some(65));
        assert_eq!(SignMagnitude.encode(-63), Some(127));
    }
}
