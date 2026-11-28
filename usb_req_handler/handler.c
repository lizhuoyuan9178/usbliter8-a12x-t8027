#include <stdint.h>
#include <stdlib.h>
#include "offsets.h"

#define USB_DIRECTION_MASK  0x80
#define USB_DEVICE2HOST     0x80
#define USB_HOST2DEVICE     0x00

#define EP0_IN  0x80

struct usb_device_request {
    uint8_t  bmRequestType;
    uint8_t  bRequest;
    uint16_t wValue;
    uint16_t wIndex;
    uint16_t wLength;
} __attribute__((packed));

enum {
    DFU_DETACH = 0,
    DFU_DNLOAD,
    DFU_UPLOAD,
    DFU_GETSTATUS,
    DFU_CLR_STATUS,
    DFU_GETSTATE,
    DFU_ABORT,
    CUSTOM_DEMOTE,
    CUSTOM_BOOT,
    CUSTOM_AES_GID,
    CUSTOM_TEST,
    CUSTOM_READ,
    CUSTOM_WRITE
};

/*
 * T8027 has a 36-bit physical address space here: SecureROM is 0x1_00000000
 * and SRAM is 0x1_9C000000.  Both have high16 == 1, so the read/write
 * primitive can be state-free and accept the 32-bit low half from
 * wValue/wIndex.  This is deliberately not a generic 64-bit primitive;
 * it covers the ROM/SRAM dump the T8027 bring-up needs.
 */
#define T8027_ADDR_HIGH 0x100000000ULL

/*
 * The test string must live in __TEXT,__text because the handler is injected
 * as a text-only blob (macho_text.py extracts only that section).
 */
__attribute__((section("__TEXT,__text"), used))
static const char test_magic[] = "usbliter8";

static int  (*orig_handle_usb_req)(struct usb_device_request *request, uint8_t **io_buffer) = (void *)HANDLE_USB_REQ;

#ifndef HANDLER_RW_ONLY
#define HANDLER_RW_ONLY 0
#endif

#if !HANDLER_RW_ONLY
static void (*platform_demote)() = (void *)PLATFORM_DEMOTE;
static void (*platform_set_remote_boot)() = (void *)PLATFORM_SET_REMOTE_BOOT;
#endif

#if WITH_PAC && !HANDLER_RW_ONLY

__attribute__((naked))
uint64_t PACIB(uint64_t ptr, uint64_t ctx) {
    asm("PACIB x0, x1");
    asm("RET");
}

#endif

int custom_handle_usb_req(struct usb_device_request *request, uint8_t **io_buffer) {
    uint8_t bmRequestType = request->bmRequestType;
    uint8_t bRequest      = request->bRequest;
    uint16_t wValue       = request->wValue;
    uint16_t wIndex       = request->wIndex;
    uint16_t wLength      = request->wLength;

    if ((bmRequestType & USB_DIRECTION_MASK) == USB_HOST2DEVICE) {
        switch (bRequest) {
#if !HANDLER_RW_ONLY
            case CUSTOM_DEMOTE: {
                platform_demote();
                return 0;
            }

            case CUSTOM_BOOT: {
                platform_set_remote_boot();

                uint64_t ptr = -1;
#if WITH_PAC
                ptr = PACIB(JUMP_AWAY, MAIN_TASK_STACK_LR + 8);
#else
                ptr = JUMP_AWAY;
#endif

                *(volatile uint64_t *)MAIN_TASK_STACK_LR = ptr;
                return 0;
            }
#endif

            case CUSTOM_WRITE: {
                /*
                 * usbliter8ctl first sends wValue=0xFFFF/wIndex=0xFFFF to
                 * set the high 16 bits.  T8027 ROM/SRAM always use high16=1,
                 * so accept and ignore that setter.
                 */
                if (wValue == 0xFFFF && wIndex == 0xFFFF) {
                    return 0;
                }

                uint64_t addr = T8027_ADDR_HIGH |
                                ((uint64_t)wValue << 16) | wIndex;
                volatile uint8_t *dst = (volatile uint8_t *)(uintptr_t)addr;
                uint8_t *src = *io_buffer;

                for (uint16_t i = 0; i < wLength; i++)
                    dst[i] = src[i];

                return 0;
            }
        }

    } else if ((bmRequestType & USB_DIRECTION_MASK) == USB_DEVICE2HOST) {
        switch (bRequest) {
            case CUSTOM_TEST: {
                /* usbliter8ctl expects the literal 9-byte "usbliter8". */
                *io_buffer = (uint8_t *)test_magic;
                return sizeof(test_magic) - 1;
            }

            case CUSTOM_READ: {
                uint64_t addr = T8027_ADDR_HIGH |
                                ((uint64_t)wValue << 16) | wIndex;
                /*
                 * Return the ROM/SRAM pointer directly instead of copying
                 * through a handler-owned bounce buffer.  The USB stack
                 * copies from *io_buffer before returning to the host.
                 */
                *io_buffer = (uint8_t *)(uintptr_t)addr;
                return wLength;
            }
        }
    }

    /* everything that doesn't fall under the conditions above goes to the original handler */
    return orig_handle_usb_req(request, io_buffer);
}
