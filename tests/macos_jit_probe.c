/*
 * Probe Apple Silicon JIT write-protection availability (APRR/SPRR).
 *
 * On bare-metal Apple Silicon, pthread_jit_write_protect_np(1) makes MAP_JIT
 * pages non-writable (SPRR permission changes from writeable to executable).
 * In virtualized macOS (such as GitHub-hosted runners, "Apple M1 (Virtual)"),
 * the SPRR permission register reads 0 and JIT write protection is not
 * enforced, so a write while "protected" succeeds.  This explains why Unicorn
 * issue #2528 (a JIT permission-state bug) cannot manifest on such a runner.
 */
#ifndef _DARWIN_C_SOURCE
#define _DARWIN_C_SOURCE 1
#endif
#include <errno.h>
#include <pthread.h>
#include <setjmp.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

#ifndef MAP_ANONYMOUS
#define MAP_ANONYMOUS MAP_ANON
#endif

static sigjmp_buf g_jmp;
static volatile sig_atomic_t g_sig;

static void handler(int sig) {
    g_sig = sig;
    siglongjmp(g_jmp, 1);
}

static uint64_t read_sprr(void) {
    uint64_t v;
    __asm__ __volatile__("isb sy\n\t"
                         "mrs %0, S3_6_c15_c1_5\n\t"
                         : "=r"(v) :: "memory");
    return v;
}

int main(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);

    int supported = pthread_jit_write_protect_supported_np();
    printf("pthread_jit_write_protect_supported_np=%d\n", supported);
    printf("sprr_initial=0x%016llx\n", (unsigned long long)read_sprr());
    pthread_jit_write_protect_np(1);
    printf("sprr_after_write_protect_1=0x%016llx\n",
           (unsigned long long)read_sprr());
    pthread_jit_write_protect_np(0);
    printf("sprr_after_write_protect_0=0x%016llx\n",
           (unsigned long long)read_sprr());

    pid_t pid = fork();
    if (pid < 0) {
        perror("fork");
        return 1;
    }
    if (pid == 0) {
        struct sigaction sa;
        memset(&sa, 0, sizeof(sa));
        sa.sa_handler = handler;
        sigemptyset(&sa.sa_mask);
        sa.sa_flags = SA_NODEFER;
        sigaction(SIGBUS, &sa, NULL);
        sigaction(SIGSEGV, &sa, NULL);

        void *p = mmap(NULL, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                       MAP_PRIVATE | MAP_ANONYMOUS | MAP_JIT, -1, 0);
        if (p == MAP_FAILED) {
            printf("map_jit=FAILED errno=%d (%s)\n", errno, strerror(errno));
            _exit(3);
        }
        printf("map_jit=OK addr=%p\n", p);
        pthread_jit_write_protect_np(1);
        printf("child_sprr_after_protect_1=0x%016llx\n",
               (unsigned long long)read_sprr());

        volatile uint8_t *q = (volatile uint8_t *)p;
        g_sig = 0;
        if (sigsetjmp(g_jmp, 1) == 0) {
            *q = 0x42;
            printf("write_while_protected=SUCCEEDED (JIT write protection NOT enforced)\n");
            _exit(0);
        }
        printf("write_while_protected=FAULT signal=%d (%s)\n", (int)g_sig,
               g_sig == SIGBUS ? "SIGBUS"
                               : (g_sig == SIGSEGV ? "SIGSEGV" : "OTHER"));
        _exit(10 + (int)g_sig);
    }

    int status = 0;
    if (waitpid(pid, &status, 0) < 0) {
        perror("waitpid");
        return 1;
    }
    if (WIFEXITED(status)) {
        printf("parent: jit_write_test child_exit=%d\n", WEXITSTATUS(status));
    } else if (WIFSIGNALED(status)) {
        printf("parent: jit_write_test child_killed_by_signal=%d\n",
               WTERMSIG(status));
    }
    return 0;
}
