//! Minimal MIDI input monitor: lists input ports, listens to every port whose name contains
//! the filter (case-insensitive) and prints each incoming message with a timestamp.
//!
//! Usage: midimon [FILTER] [SECONDS]
//!   FILTER   part of the port name, default "Bifrost"; "" listens to all ports
//!   SECONDS  how long to listen, default 0 = until Ctrl+C
//!
//! Works on macOS (CoreMIDI), Linux (ALSA) and Windows (WinMM) via `midir`.

use std::process::ExitCode;
use std::thread;
use std::time::{Duration, Instant};

use midir::{Ignore, MidiInput};

fn describe(msg: &[u8]) -> String {
    let hex = || msg.iter().map(|b| format!("{b:02X}")).collect::<Vec<_>>().join(" ");
    let Some(&status) = msg.first() else { return "(empty)".into() };
    let ch = (status & 0x0F) + 1;
    let d1 = msg.get(1).copied().unwrap_or(0);
    let d2 = msg.get(2).copied().unwrap_or(0);
    match status & 0xF0 {
        0x90 if d2 > 0 => format!("Note On   ch{ch:<2}  note {d1:3}  vel {d2:3}"),
        0x90 | 0x80 => format!("Note Off  ch{ch:<2}  note {d1:3}"),
        0xB0 => format!("CC        ch{ch:<2}  cc   {d1:3}  val {d2:3}"),
        _ => format!("RAW       {}", hex()),
    }
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.iter().any(|a| a == "-h" || a == "--help") {
        eprintln!("usage: midimon [FILTER] [SECONDS]   (FILTER default \"Bifrost\", SECONDS 0 = forever)");
        return ExitCode::SUCCESS;
    }
    let filter = args.first().cloned().unwrap_or_else(|| "Bifrost".into()).to_lowercase();
    let seconds: u64 = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(0);

    let probe = match MidiInput::new("midimon") {
        Ok(m) => m,
        Err(e) => {
            eprintln!("cannot open MIDI: {e}");
            return ExitCode::FAILURE;
        }
    };

    println!("Inputs:");
    let mut matched = Vec::new();
    for port in probe.ports() {
        let name = probe.port_name(&port).unwrap_or_else(|_| "?".into());
        let hit = name.to_lowercase().contains(&filter);
        println!("  {} {name}", if hit { "*" } else { " " });
        if hit {
            matched.push((port, name));
        }
    }
    if matched.is_empty() {
        println!("no input matching \"{filter}\"");
        return ExitCode::FAILURE;
    }

    // One MidiInput per connection: connect() consumes it
    let start = Instant::now();
    let mut connections = Vec::new();
    for (port, name) in matched {
        let mut input = match MidiInput::new("midimon") {
            Ok(m) => m,
            Err(e) => {
                eprintln!("cannot open MIDI: {e}");
                return ExitCode::FAILURE;
            }
        };
        // Show everything, including SysEx, clock and Active Sensing
        input.ignore(Ignore::None);
        let label = name.clone();
        match input.connect(
            &port,
            "midimon-in",
            move |_, msg, _| {
                let t = start.elapsed().as_secs_f64();
                println!("{t:8.3}  {label}  {}", describe(msg));
            },
            (),
        ) {
            Ok(c) => connections.push(c),
            Err(e) => eprintln!("cannot connect to {name}: {e}"),
        }
    }
    if connections.is_empty() {
        return ExitCode::FAILURE;
    }

    if seconds == 0 {
        println!("listening, Ctrl+C to quit...");
        loop {
            thread::park();
        }
    }
    println!("listening {seconds} s...");
    thread::sleep(Duration::from_secs(seconds));
    ExitCode::SUCCESS
}

#[cfg(test)]
mod tests {
    use super::describe;

    #[test]
    fn describes_common_messages() {
        assert!(describe(&[0x90, 127, 127]).starts_with("Note On   ch1 "));
        assert!(describe(&[0x90, 127, 0]).starts_with("Note Off"));
        assert!(describe(&[0x80, 127, 0]).starts_with("Note Off"));
        assert!(describe(&[0xBF, 16, 65]).starts_with("CC        ch16"));
        assert_eq!(describe(&[0xFE]), "RAW       FE");
    }
}
