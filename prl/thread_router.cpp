// PRL-03: ejecutable de validación del router de hilos.
//
// La lógica vive en sdk/native/include/thread_router.h y la comparten este
// ejecutable y la biblioteca del SDK, para que la equivalencia se pueda
// comprobar en cada campaña y no solo una vez.
#include <iostream>
#include <string>

#include "../sdk/native/include/thread_router.h"

int main(int argc, char** argv) {
    unsigned cap = 4;
    if (argc > 2) return 2;
    if (argc == 2) {
        try {
            std::string s = argv[1];
            size_t pos = 0;
            auto n = std::stoul(s, &pos);
            if (pos != s.size() || n < 1 || n > 4) return 2;
            cap = unsigned(n);
        } catch (...) {
            return 2;
        }
    }
    auto r = detect(cap);
    std::cout << "{\"logical\":" << r.logical << ",\"affinity\":" << r.affinity
              << ",\"quota\":" << r.quota
              << ",\"quota_known\":" << (r.quota_known ? "true" : "false")
              << ",\"eligible\":" << r.eligible << "}\n";
    return 0;
}
