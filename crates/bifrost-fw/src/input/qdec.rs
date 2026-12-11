//! Central optical encoder: QDEC + hardware pulse counter -> InputEvent::Encoder.
//!
//! The embassy `Qdec::read()` is not used: it snapshots ACC when called but returns only on
//! the next REPORTRDY, so the tail of a turn hangs until the knob moves again, and it does
//! not expose ACCDBL. Instead the task polls on a fixed period: READCLRACC and a counter
//! capture back to back give one consistent window of (ACC, ACCDBL, pulses).

use bifrost_core::mapping::ENC_TUNE;
use bifrost_core::tune::TuneFusion;
use bifrost_core::InputEvent;
use embassy_nrf::pac;
use embassy_time::{Duration, Instant, Ticker};
use log::info;

use crate::board::TuneEncoder;
use crate::pipeline::EVENTS;

/// Window length. ACC saturates at +-1023 and QDEC tops out near 7800 edges/s, so 2 ms is
/// far from overflow; ACCDBL saturates at 15, but only "non-zero" matters.
const POLL: Duration = Duration::from_millis(2);

/// QDEC sample period in microseconds; must match `board.rs`
const SAMPLE_US: u64 = 128;

/// Capture/compare register used to snapshot the pulse counter
const CC_SNAPSHOT: usize = 0;

#[embassy_executor::task]
pub async fn qdec_task(tune: TuneEncoder) {
    // The driver keeps the peripheral configured and sampling; registers are read directly
    let TuneEncoder { qdec: _qdec, pulses, .. } = tune;
    let q = pac::QDEC;

    let mut fusion = TuneFusion::new();
    // Edges not yet accepted by EVENTS (queue full): sent with the next window
    let mut pending: i32 = 0;

    // Start from a clean window
    q.tasks_readclracc().write_value(1);
    let mut last_pulses = pulses.cc(CC_SNAPSHOT).capture();
    let mut last_at = Instant::now();

    // TEMP (Task 5, Step 3): per-second stats for calibration
    let mut stat_edges: i32 = 0;
    let mut stat_abs: u32 = 0;
    let mut stat_spin: u32 = 0;
    let mut stat_pulses: u32 = 0;
    let mut stat_since = Instant::now();

    let mut ticker = Ticker::every(POLL);
    loop {
        ticker.next().await;

        q.tasks_readclracc().write_value(1);
        let now_pulses = pulses.cc(CC_SNAPSHOT).capture();
        // ACCREAD is a sign-extended 32-bit value in -1024..=1023
        let acc = q.accread().read() as i32;
        let dbl = q.accdblread().read().accdblread() as u32;
        let now = Instant::now();
        let n = now_pulses.wrapping_sub(last_pulses);
        last_pulses = now_pulses;
        // Real window length, not POLL: the ticker catches up late ticks with short windows
        let samples = ((now - last_at).as_micros() / SAMPLE_US) as u32;
        last_at = now;

        let report = fusion.update(acc, dbl, n, samples);

        stat_edges = stat_edges.saturating_add(report.edges);
        stat_abs = stat_abs.saturating_add(report.edges.unsigned_abs());
        stat_pulses = stat_pulses.saturating_add(n);
        if report.spin {
            stat_spin += 1;
        }
        if stat_since.elapsed() >= Duration::from_secs(1) {
            if stat_abs != 0 || stat_pulses != 0 {
                info!(
                    "энкодер: фронтов {} (модуль {}), импульсов A {}, окон раскрутки {}",
                    stat_edges, stat_abs, stat_pulses, stat_spin
                );
            }
            stat_edges = 0;
            stat_abs = 0;
            stat_spin = 0;
            stat_pulses = 0;
            stat_since = Instant::now();
        }

        pending = pending.saturating_add(report.edges);
        if pending != 0 && EVENTS.try_send(InputEvent::Encoder { id: ENC_TUNE, delta: pending }).is_ok() {
            pending = 0;
        }
    }
}
