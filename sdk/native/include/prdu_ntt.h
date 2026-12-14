#ifndef PRDU_NTT_H
#define PRDU_NTT_H

#include <stddef.h>
#include <stdint.h>

#if defined(_WIN32)
#if defined(PRDU_NTT_BUILD)
#define PRDU_NTT_API __declspec(dllexport)
#else
#define PRDU_NTT_API __declspec(dllimport)
#endif
#else
#define PRDU_NTT_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

typedef struct prdu_engine prdu_engine;

enum prdu_status {
    PRDU_OK = 0,
    PRDU_INVALID_ARGUMENT = 1,
    PRDU_INVALID_INPUT = 2,
    PRDU_RESOURCE_LIMIT = 3,
    PRDU_OUT_OF_MEMORY = 4,
    PRDU_NATIVE_ERROR = 5,
    PRDU_INTERNAL_ERROR = 6
};

enum prdu_mode {
    PRDU_MODE_AUTO = 0,
    PRDU_MODE_SINGLE = 1,
    PRDU_MODE_RESIDENT = 2,
    PRDU_MODE_WORKSPACE = 3
};

typedef struct prdu_engine_stats {
    size_t cached_table_bytes;
    size_t table_budget_bytes;
    size_t cached_plans;
    uint64_t cache_hits;
    uint64_t cache_misses;
    uint64_t single_calls;
    uint64_t single_fallbacks;
    int eligible_threads;
    size_t cached_workspace_bytes;
    size_t workspace_budget_bytes;
} prdu_engine_stats;

PRDU_NTT_API int prdu_engine_create(
    const char* native_directory,
    int requested_threads,
    int eligible_threads,
    size_t table_budget_bytes,
    prdu_engine** result);

/* Elegibilidad conservadora de hilos para esta máquina y este proceso.
 * Devuelve entre 1 y requested; usa la misma lógica que thread_router, ahora
 * dentro de la biblioteca para no crear un proceso en cada arranque. */
PRDU_NTT_API int prdu_engine_eligible_threads(int requested_threads);

PRDU_NTT_API int prdu_engine_correlate(
    prdu_engine* engine,
    const uint8_t* bits,
    size_t input_length,
    uint32_t* output,
    size_t output_capacity,
    size_t* output_length,
    int mode,
    int* native_status);

PRDU_NTT_API int prdu_engine_get_stats(
    prdu_engine* engine,
    prdu_engine_stats* result);

PRDU_NTT_API void prdu_engine_destroy(prdu_engine* engine);
PRDU_NTT_API const char* prdu_status_message(int status);

#ifdef __cplusplus
}
#endif

#endif
