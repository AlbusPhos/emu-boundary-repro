/*
 * Native #2462 probe: AArch64 signed LSE min/max with narrow operands
 * (Linux and macOS).
 *
 * Executes the five instruction encodings from Unicorn issue #2462's
 * repro.py verbatim via .word in inline asm, using the same registers as the
 * issue (source in x0/w0, address in x1, old memory value returned in x2/w2):
 *
 *   LDSMAXAB   0x38a04022   (ldsmaxab w0, w2, [x1])
 *   LDSMINAB   0x38a05022   (ldsminab w0, w2, [x1])
 *   LDSMAXAH   0x78a04022   (ldsmaxah w0, w2, [x1])
 *   LDSMAXAL W 0xb8e04022   (ldsmaxal w0, w2, [x1])
 *   LDSMAXAL X 0xf8e04022   (ldsmaxal x0, x2, [x1])
 *
 * Before executing, checks whether the OS/CPU advertises ARMv8.1 atomics:
 *   Linux: getauxval(AT_HWCAP) & HWCAP_ATOMICS
 *   macOS: sysctlbyname("hw.optional.armv8_1_atomics")
 * If not supported (and --force was not passed), prints SKIP and exits 0.
 */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef __linux__
#include <sys/auxv.h>
#include <asm/hwcap.h>
#endif
#ifdef __APPLE__
#include <sys/sysctl.h>
#endif

#ifndef HWCAP_ATOMICS
#define HWCAP_ATOMICS (1u << 8)
#endif

static int hw_lse_supported(void) {
#ifdef __linux__
    unsigned long hwcap = getauxval(AT_HWCAP);
    int supported = (hwcap & HWCAP_ATOMICS) != 0;
    printf("HWCAP=0x%lx HWCAP_ATOMICS=%s\n",
           hwcap, supported ? "set" : "not_set");
    return supported;
#elif defined(__APPLE__)
    int val = 0;
    size_t len = sizeof(val);
    if (sysctlbyname("hw.optional.armv8_1_atomics", &val, &len, NULL, 0) != 0) {
        printf("sysctl hw.optional.armv8_1_atomics=unavailable\n");
        return 0;
    }
    printf("sysctl hw.optional.armv8_1_atomics=%d\n", val);
    return val != 0;
#else
    printf("LSE support detection: unsupported platform\n");
    return 0;
#endif
}

static uint64_t ldsmaxab_probe(void *p, uint64_t src) {
    register uint64_t x0 __asm__("x0") = src;
    register uint64_t x1 __asm__("x1") = (uint64_t)p;
    register uint64_t x2 __asm__("x2");
    __asm__ volatile(".word 0x38a04022\n\t"
                     : "+r"(x0), "=r"(x2) : "r"(x1) : "memory");
    return x2;
}

static uint64_t ldsminab_probe(void *p, uint64_t src) {
    register uint64_t x0 __asm__("x0") = src;
    register uint64_t x1 __asm__("x1") = (uint64_t)p;
    register uint64_t x2 __asm__("x2");
    __asm__ volatile(".word 0x38a05022\n\t"
                     : "+r"(x0), "=r"(x2) : "r"(x1) : "memory");
    return x2;
}

static uint64_t ldsmaxah_probe(void *p, uint64_t src) {
    register uint64_t x0 __asm__("x0") = src;
    register uint64_t x1 __asm__("x1") = (uint64_t)p;
    register uint64_t x2 __asm__("x2");
    __asm__ volatile(".word 0x78a04022\n\t"
                     : "+r"(x0), "=r"(x2) : "r"(x1) : "memory");
    return x2;
}

static uint64_t ldsmaxal_w_probe(void *p, uint64_t src) {
    register uint64_t x0 __asm__("x0") = src;
    register uint64_t x1 __asm__("x1") = (uint64_t)p;
    register uint64_t x2 __asm__("x2");
    __asm__ volatile(".word 0xb8e04022\n\t"
                     : "+r"(x0), "=r"(x2) : "r"(x1) : "memory");
    return x2;
}

static uint64_t ldsmaxal_x_probe(void *p, uint64_t src) {
    register uint64_t x0 __asm__("x0") = src;
    register uint64_t x1 __asm__("x1") = (uint64_t)p;
    register uint64_t x2 __asm__("x2");
    __asm__ volatile(".word 0xf8e04022\n\t"
                     : "+r"(x0), "=r"(x2) : "r"(x1) : "memory");
    return x2;
}

static void report(const char *name, uint32_t word, uint64_t mem, unsigned bits,
                   uint64_t returned, uint64_t expected_mem,
                   uint64_t expected_returned) {
    uint64_t mask = (bits == 64) ? ~0ULL : ((1ULL << bits) - 1ULL);
    mem &= mask;
    expected_mem &= mask;
    expected_returned &= mask;
    int ok = (mem == expected_mem) && ((returned & mask) == expected_returned);
    printf("%s: word=0x%08x memory=%0*llx returned=%016llx "
           "expected_memory=%0*llx expected_returned=%016llx match=%s\n",
           name, word, (int)(bits / 4), (unsigned long long)mem,
           (unsigned long long)returned,
           (int)(bits / 4), (unsigned long long)expected_mem,
           (unsigned long long)expected_returned, ok ? "YES" : "NO");
}

int main(int argc, char **argv) {
    int force = 0;
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--force") == 0) force = 1;
    }
    int supported = hw_lse_supported();
    if (!supported && !force) {
        printf("SKIP: LSE (ARMv8.1 atomics) not advertised by CPU/OS\n");
        return 0;
    }
    if (!supported && force) {
        printf("WARNING: --force set; executing LSE despite unsupported hwcap/sysctl\n");
    }

    {
        uint64_t mem = 0x00;
        uint64_t ret = ldsmaxab_probe(&mem, 0xb4);
        report("LDSMAXAB", 0x38a04022u, mem, 8, ret, 0x00, 0x00);
    }
    {
        uint64_t mem = 0xF8;
        uint64_t ret = ldsminab_probe(&mem, 0x00);
        report("LDSMINAB", 0x38a05022u, mem, 8, ret, 0xf8, 0xf8);
    }
    {
        uint64_t mem = 0xF088;
        uint64_t ret = ldsmaxah_probe(&mem, 0x0f03);
        report("LDSMAXAH", 0x78a04022u, mem, 16, ret, 0x0f03, 0xf088);
    }
    {
        uint64_t mem = 0x0000007B;
        uint64_t ret = ldsmaxal_w_probe(&mem, 0xd2a9a464);
        report("LDSMAXAL W", 0xb8e04022u, mem, 32, ret, 0x7b, 0x7b);
    }
    {
        uint64_t mem = 0x0;
        uint64_t ret = ldsmaxal_x_probe(&mem, 0xffffffffffffffb4ULL);
        report("LDSMAXAL X", 0xf8e04022u, mem, 64, ret, 0x0, 0x0);
    }
    return 0;
}
