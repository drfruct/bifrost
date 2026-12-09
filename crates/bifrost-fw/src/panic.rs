//! The dongle has no debugger, so a panic means red LED (P0.08, active-low) and an endless loop.
//! GPIO registers are written directly: the HAL state cannot be trusted inside a panic.

#[panic_handler]
fn panic(_info: &core::panic::PanicInfo) -> ! {
    const P0_BASE: usize = 0x5000_0000;
    const OUTCLR: usize = P0_BASE + 0x50C;
    const DIRSET: usize = P0_BASE + 0x518;
    const RED: u32 = 1 << 8;
    cortex_m::interrupt::disable();
    unsafe {
        core::ptr::write_volatile(OUTCLR as *mut u32, RED);
        core::ptr::write_volatile(DIRSET as *mut u32, RED);
    }
    loop {
        cortex_m::asm::wfi();
    }
}
