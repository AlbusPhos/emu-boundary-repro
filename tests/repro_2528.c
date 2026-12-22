/*
 * Official reproducer for Unicorn issue #2528 (Apple Silicon JIT permissions
 * in nested emulation calls), copied from
 * https://github.com/unicorn-engine/unicorn/issues/2528
 *
 * Compile with -DUSE_STOP_WORKAROUND to enable the issue's commented-out
 * uc_emu_stop(uc) workaround.
 */
#include <stdio.h>
#include <stdlib.h>
#include <unicorn/unicorn.h>

#define CHECK(call) do {                         \
    uc_err err = (call);                         \
    if (err != UC_ERR_OK) {                      \
        fprintf(stderr, "%s: %s\n", #call, uc_strerror(err)); \
        exit(1);                                 \
    }                                            \
} while (0)

static void on_intr(uc_engine *uc, uint32_t intno, void *data)
{
    (void)intno;
    (void)data;
    uint32_t ip = 0x1002;
    CHECK(uc_emu_start(uc, 0x1002, 0x1006, 0, 0));
    CHECK(uc_reg_write(uc, UC_X86_REG_EIP, &ip));

#ifdef USE_STOP_WORKAROUND
    /* WORKAROUND from the issue: call stop inside the nested emulation. */
    CHECK(uc_emu_stop(uc));
#endif
}

int main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    unsigned int major = 0, minor = 0;
    unsigned int ver = uc_version(&major, &minor);
    printf("unicorn_version=%u.%u.%u\n",
           (ver >> 24) & 0xff, (ver >> 16) & 0xff, (ver >> 8) & 0xff);
    printf("uc_version_hex=0x%08x api=%u.%u\n", ver, major, minor);
#ifdef USE_STOP_WORKAROUND
    printf("workaround=uc_emu_stop\n");
#else
    printf("workaround=none\n");
#endif

    uc_engine *uc;
    uc_hook hook;
    const uint8_t code[] = {0xcd, 0x80, 0xeb, 0x02, 0x90, 0x90, 0x90};

    CHECK(uc_open(UC_ARCH_X86, UC_MODE_32, &uc));
    CHECK(uc_mem_map(uc, 0x1000, 0x1000, UC_PROT_ALL));
    CHECK(uc_mem_write(uc, 0x1000, code, sizeof code));
    CHECK(uc_hook_add(uc, &hook, UC_HOOK_INTR, on_intr, NULL, 1, 0));
    CHECK(uc_emu_start(uc, 0x1000, 0x1007, 0, 0));
    uint32_t ip;
    CHECK(uc_reg_read(uc, UC_X86_REG_EIP, &ip));
    printf("EIP = %#x\n", ip);
    CHECK(uc_close(uc));
    return ip != 0x1007;
}
