/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * The T6031 host links the full production kboot_gpu.c / kboot_display_handoff.c, whose other
 * SoC paths (T6050 DCP6 framebuffer, T6050 GPU text hash, G17C heap sizing, T8152 GPU) reach
 * symbols this fixture does not model. Reaching one from a T6031 scenario is a failure.
 */
#ifndef T6031_UNMODELLED_H
#define T6031_UNMODELLED_H
#include <stdbool.h>
#include <stddef.h>
#include <stdlib.h>

#include "types.h"
#include "xnuboot.h"

/* Zero: no boot framebuffer and no RAM window for the T6050 DCP6 paths. */
struct boot_args cur_boot_args;

void aura_sha256(const void *data, size_t size, u8 digest[32]);
void aura_sha256(const void *data, size_t size, u8 digest[32])
{
    (void)data;
    (void)size;
    (void)digest;
    abort();
}

bool heapblock_malloc_fits(size_t size);
bool heapblock_malloc_fits(size_t size)
{
    (void)size;
    abort();
}

int dt_set_gpu_t8152(void *dt);
int dt_set_gpu_t8152(void *dt)
{
    (void)dt;
    abort();
}
#endif
