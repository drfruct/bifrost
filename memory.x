MEMORY
{
    /* 0x00000000-0x00001000: Nordic MBR
       0x000E0000-0x00100000: Open USB DFU bootloader */
    FLASH : ORIGIN = 0x00001000, LENGTH = 0x000DF000

    /* Первые 8 байт RAM занимает MBR: по адресу 0x20000000 он хранит адрес,
       куда форвардить прерывания. Если приложение затрёт эти байты (а .bss/.data
       затирают), первое же прерывание (RTC1 у embassy-time) улетает в никуда. */
    RAM   : ORIGIN = 0x20000008, LENGTH = 0x0003FFF8
}
