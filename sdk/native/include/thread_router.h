// PRL-03: elegibilidad de hilos por proceso, conservadora, no una predicción de
// rendimiento. Vive en un encabezado para que el ejecutable de validación y la
// biblioteca del SDK usen exactamente la misma lógica.
#ifndef PRDU_THREAD_ROUTER_H
#define PRDU_THREAD_ROUTER_H

#include <algorithm>
#include <fstream>
#include <string>
#include <thread>

#if defined(_WIN32)
#define NOMINMAX
#include <windows.h>
#elif defined(__linux__)
#include <sched.h>
#include <unistd.h>
#endif

struct Resources {
    unsigned logical;
    unsigned affinity;
    unsigned quota;
    unsigned eligible;
    bool quota_known;
};

inline unsigned min_positive(unsigned a, unsigned b) { return b ? std::min(a, b) : a; }

inline Resources detect(unsigned requested) {
    unsigned logical = std::thread::hardware_concurrency();
    if (!logical) logical = 1;
    unsigned affinity = logical, quota = 0;
    bool known = false;
#if defined(_WIN32)
    DWORD_PTR mask = 0, system = 0;
    if (GetProcessAffinityMask(GetCurrentProcess(), &mask, &system)) {
        unsigned n = 0;
        while (mask) {
            n += unsigned(mask & 1);
            mask >>= 1;
        }
        if (n) affinity = n;
    }
#elif defined(__linux__)
    cpu_set_t mask;
    CPU_ZERO(&mask);
    if (sched_getaffinity(0, sizeof(mask), &mask) == 0 && CPU_COUNT(&mask) > 0) {
        affinity = unsigned(CPU_COUNT(&mask));
    }
    std::ifstream v2("/sys/fs/cgroup/cpu.max");
    std::string q;
    unsigned long long period = 0;
    if (v2 >> q >> period && period) {
        if (q == "max") {
            known = true;
        } else {
            try {
                auto x = std::stoull(q);
                quota = unsigned(std::max(1ULL, x / period));
                known = true;
            } catch (...) {
            }
        }
    }
    if (!known) {
        std::ifstream qf("/sys/fs/cgroup/cpu/cpu.cfs_quota_us"),
            pf("/sys/fs/cgroup/cpu/cpu.cfs_period_us");
        long long q1 = 0, p1 = 0;
        if (qf >> q1 && pf >> p1 && p1 > 0) {
            known = true;
            if (q1 > 0) quota = unsigned(std::max(1LL, q1 / p1));
        }
    }
#endif
    unsigned eligible = std::max(1u, std::min({logical, affinity, std::max(1u, requested)}));
    eligible = min_positive(eligible, quota);
    return {logical, affinity, quota, eligible, known};
}

#endif  // PRDU_THREAD_ROUTER_H
