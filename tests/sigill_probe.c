/*
 * Native AArch64 instruction probe for Unicorn issue #2500 (Linux + macOS).
 *
 * For each encoding given on the command line, forks a child, installs
 * SIGILL/SIGSEGV/SIGBUS/SIGFPE handlers, writes the word followed by RET into
 * an anonymous page (RW first, then mprotect RX so W^X on Apple Silicon is
 * respected), and calls it.  If the encoding is unallocated on AArch64 EL0,
 * the OS delivers SIGILL (Linux) or EXC_BAD_INSTRUCTION/SIGILL (macOS); the
 * handler siglongjmps back and the child reports the signal.  The parent
 * collects the child's status.
 */
#define _GNU_SOURCE
#include <errno.h>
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

static const char *signame(int sig) {
    switch (sig) {
    case SIGILL: return "SIGILL";
    case SIGSEGV: return "SIGSEGV";
    case SIGBUS: return "SIGBUS";
    case SIGFPE: return "SIGFPE";
    default: return "OTHER";
    }
}

/* Runs in child. Returns 0 if instruction returned normally, or signal no. */
static int run_word(uint32_t word) {
    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = handler;
    sigemptyset(&sa.sa_mask);
    sa.sa_flags = SA_NODEFER;
    sigaction(SIGILL, &sa, NULL);
    sigaction(SIGSEGV, &sa, NULL);
    sigaction(SIGBUS, &sa, NULL);
    sigaction(SIGFPE, &sa, NULL);

    uint32_t *code = mmap(NULL, 4096, PROT_READ | PROT_WRITE,
                          MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (code == MAP_FAILED) {
        perror("mmap");
        return -1;
    }
    code[0] = word;
    code[1] = 0xd65f03c0u; /* RET */
    __builtin___clear_cache((char *)code, (char *)code + 8);
    if (mprotect(code, 4096, PROT_READ | PROT_EXEC) != 0) {
        perror("mprotect(PROT_READ|PROT_EXEC)");
        return -1;
    }
    __builtin___clear_cache((char *)code, (char *)code + 8);

    g_sig = 0;
    if (sigsetjmp(g_jmp, 1) == 0) {
        ((void (*)(void))code)();
        return 0;
    }
    return (int)g_sig;
}

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "usage: %s <hex-word> [hex-word...]\n", argv[0]);
        return 2;
    }
    for (int i = 1; i < argc; i++) {
        uint32_t word = (uint32_t)strtoul(argv[i], NULL, 16);
        fflush(stdout);
        pid_t pid = fork();
        if (pid < 0) {
            perror("fork");
            return 1;
        }
        if (pid == 0) {
            int sig = run_word(word);
            if (sig == 0) {
                printf("word=0x%08x result=returned_normally\n", word);
                fflush(stdout);
                _exit(0);
            }
            if (sig < 0) _exit(2);
            printf("word=0x%08x result=signal signal=%d (%s)\n",
                   word, sig, signame(sig));
            fflush(stdout);
            _exit(100 + sig);
        }
        int status = 0;
        if (waitpid(pid, &status, 0) < 0) {
            perror("waitpid");
            return 1;
        }
        if (WIFEXITED(status)) {
            printf("parent: word=0x%08x child_exit=%d\n", word, WEXITSTATUS(status));
        } else if (WIFSIGNALED(status)) {
            printf("parent: word=0x%08x child_killed_by_signal=%d (%s)\n",
                   word, WTERMSIG(status), signame(WTERMSIG(status)));
        } else {
            printf("parent: word=0x%08x child_status=0x%x\n", word, status);
        }
        fflush(stdout);
    }
    return 0;
}
