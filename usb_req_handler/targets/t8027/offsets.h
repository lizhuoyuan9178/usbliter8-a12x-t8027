// T8027 / A12X-A12Z SecureROM (iPad Pro 2018)
//
// These are the handler-side constants used by usb_req_handler/handler.c.
// They are derived from the T8027 SecureROM image and the same ROM-symbol
// layout that the A12 (T8020) handler uses.  They are NOT yet confirmed on
// physical A12X hardware: the first PWND run must dump the ROM and verify
// each address before CUSTOM_DEMOTE / CUSTOM_BOOT are trusted.
//
// Keep this file target-local: do not merge T8020 values into it.

#ifndef T8027_OFFSETS_H
#define T8027_OFFSETS_H

// Original USB request handler in SecureROM.
#define HANDLE_USB_REQ              0x10000EDEC

// platform_demote() and platform_set_remote_boot() entry points.
#define PLATFORM_DEMOTE             0x10000844C
#define PLATFORM_SET_REMOTE_BOOT    0x100006E9C

// Saved LR slot in the main task stack (same layout as T8020).
#define MAIN_TASK_STACK_LR          0x19C01DF08

// Return-to-EL0 trampoline used after CUSTOM_BOOT.
#define JUMP_AWAY                   0x1000020A0

#endif // T8027_OFFSETS_H
