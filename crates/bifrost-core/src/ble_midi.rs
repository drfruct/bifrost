//! BLE-MIDI packet encoding (MIDI over Bluetooth LE spec, no running status).


use crate::MidiMessage;

/// Writes a BLE-MIDI packet: header byte 0x80 | ((ts >> 7) & 0x3F), then for every message
/// 0x80 | (ts & 0x7F), status, data1, data2. `next` is called only while `buf` has room for
/// 4 more bytes. Returns the length; 0 if there were no messages or `buf` is shorter than
/// 5 bytes. Running status is not used.
pub fn encode_ble_packet(
    buf: &mut [u8],
    timestamp_ms: u16,
    mut next: impl FnMut() -> Option<MidiMessage>,
) -> usize {
    if buf.len() < 5 {
        return 0;
    }
    buf[0] = 0x80 | ((timestamp_ms >> 7) & 0x3F) as u8;
    let ts_low = 0x80 | (timestamp_ms & 0x7F) as u8;
    let mut pos = 1;
    while pos + 4 <= buf.len() {
        let Some(msg) = next() else { break };
        buf[pos..pos + 4].copy_from_slice(&[ts_low, msg.status, msg.data1, msg.data2]);
        pos += 4;
    }
    if pos == 1 {
        0
    } else {
        pos
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::MidiMessage;

    #[test]
    fn ble_packet_single() {
        let mut buf = [0u8; 20];
        let mut msgs = [MidiMessage::control_change(0, 16, 65)].into_iter();
        let len = encode_ble_packet(&mut buf, 0x0ABC, || msgs.next());
        assert_eq!(len, 5);
        assert_eq!(buf[..5], [0x95, 0xBC, 0xB0, 16, 65]);
    }

    #[test]
    fn ble_packet_fills_buffer() {
        let mut buf = [0u8; 20];
        let mut calls = 0;
        let len = encode_ble_packet(&mut buf, 0, || {
            calls += 1;
            Some(MidiMessage::control_change(0, 16, 65))
        });
        assert_eq!(len, 17);
        assert_eq!(calls, 4);
    }

    #[test]
    fn ble_packet_empty() {
        let mut buf = [0u8; 20];
        assert_eq!(encode_ble_packet(&mut buf, 0, || None), 0);

        let mut short = [0u8; 4];
        let mut calls = 0;
        let len = encode_ble_packet(&mut short, 0, || {
            calls += 1;
            Some(MidiMessage::control_change(0, 16, 65))
        });
        assert_eq!(len, 0);
        assert_eq!(calls, 0);
    }
}
