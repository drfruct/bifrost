MEMORY
{
    /* Flash after MBR (0x1000), up to bootloader region */
    FLASH : ORIGIN = 0x00001000, LENGTH = 0x000DF000
    RAM   : ORIGIN = 0x20000000, LENGTH = 0x00040000
}
