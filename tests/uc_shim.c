/*
 * Non-variadic shim for uc_hook_add, used only by the optional ctypes test on
 * macOS arm64 (Apple's arm64 ABI passes variadic arguments on the stack, so a
 * direct ctypes call to variadic uc_hook_add is not ABI-safe there).
 */
#include <stddef.h>

typedef struct uc_struct uc_engine;
typedef size_t uc_hook;
typedef int uc_err;

extern uc_err uc_hook_add(uc_engine *uc, uc_hook *hh, int type, void *callback,
                          void *user_data, unsigned long long begin,
                          unsigned long long end, ...);

uc_err shim_hook_intr(uc_engine *uc, uc_hook *hh, void *callback, void *user_data) {
    return uc_hook_add(uc, hh, 1 /* UC_HOOK_INTR */, callback, user_data, 1, 0);
}
