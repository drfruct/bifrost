MEMORY
{
    /* 0x00000000-0x00001000: Nordic MBR
       0x000E0000-0x00100000: Open USB DFU bootloader */
    FLASH : ORIGIN = 0x00001000, LENGTH = 0x000DF000

    /* The first 8 bytes of RAM belong to the MBR: at 0x20000000 it keeps the address
       to forward interrupts to. If the application overwrites them (and .bss/.data
       would), the very first interrupt (RTC1 for embassy-time) jumps into nowhere. */
    RAM   : ORIGIN = 0x20000008, LENGTH = 0x0003FFF8
}
