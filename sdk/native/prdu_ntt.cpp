#define PRDU_NTT_BUILD
#include "include/prdu_ntt.h"

#include <algorithm>
#include <cstdint>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <filesystem>
#include <fstream>
#include <list>
#include <memory>
#include <mutex>
#include <new>
#include <sstream>
#include <string>
#include <unordered_map>

#if defined(_WIN32)
#define NOMINMAX
#include <windows.h>
using LibraryHandle = HMODULE;
static LibraryHandle open_library(const std::filesystem::path& path) {
    return LoadLibraryExW(path.c_str(), nullptr,
        LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
}
static void* find_symbol(LibraryHandle library, const char* name) {
    return reinterpret_cast<void*>(GetProcAddress(library, name));
}
static void close_library(LibraryHandle library) {
    if (library) FreeLibrary(library);
}
static const char* native_suffix = ".dll";
static const char* native_prefix = "";
#else
#include <dlfcn.h>
using LibraryHandle = void*;
static LibraryHandle open_library(const std::filesystem::path& path) {
    return dlopen(path.c_str(), RTLD_NOW | RTLD_LOCAL);
}
static void* find_symbol(LibraryHandle library, const char* name) {
    return dlsym(library, name);
}
static void close_library(LibraryHandle library) {
    if (library) dlclose(library);
}
static const char* native_suffix = ".so";
static const char* native_prefix = "lib";
#endif

using CreatePlan = void* (*)(int);
using CreatePlanThreads = void* (*)(int, int);
using DestroyPlan = void (*)(void*);
using ExecutePlan = int (*)(const void*, const uint8_t*, int, uint32_t*, int);
using CreateWorkspace = void* (*)(int);
using DestroyWorkspace = void (*)(void*);
using ExecuteWorkspace = int (*)(
    const void*, void*, const uint8_t*, int, uint32_t*, int);
using SimdAvailable = int (*)();

struct NativeApi {
    LibraryHandle library = nullptr;
    CreatePlan create = nullptr;
    CreatePlanThreads create_threads = nullptr;
    DestroyPlan destroy = nullptr;
    ExecutePlan execute = nullptr;
    CreateWorkspace workspace_create = nullptr;
    DestroyWorkspace workspace_destroy = nullptr;
    ExecuteWorkspace workspace_execute = nullptr;
    SimdAvailable simd_available = nullptr;

    NativeApi() = default;
    NativeApi(const NativeApi&) = delete;
    NativeApi& operator=(const NativeApi&) = delete;
    ~NativeApi() { close_library(library); }

    template <typename Function>
    bool bind(Function& target, const char* name) {
        target = reinterpret_cast<Function>(find_symbol(library, name));
        return target != nullptr;
    }

    bool load(const std::filesystem::path& directory, const char* stem,
        const char* create_name, bool threaded_create, const char* destroy_name,
        const char* execute_name, const char* simd_name) {
        const auto path = directory / (std::string(native_prefix) + stem + native_suffix);
        library = open_library(path);
        if (!library) return false;
        if (threaded_create) {
            if (!bind(create_threads, create_name)) return false;
        } else if (!bind(create, create_name)) {
            return false;
        }
        return bind(destroy, destroy_name) && bind(execute, execute_name)
            && bind(simd_available, simd_name);
    }
};

enum class Backend : uint8_t { n089, n0921, n093, n093_ws, n093j };


// Modos de seleccion para la experimentacion de la v2. Por defecto el motor se
// comporta como el release: usa la politica calibrada.
enum class BackendMode { calibrated, fixed_small_ws, race };

static BackendMode backend_mode() {
    const char* value = std::getenv("PRDU_BACKEND_MODE");
    if (!value) return BackendMode::calibrated;
    if (std::strcmp(value, "fixed_ws") == 0) return BackendMode::fixed_small_ws;
    if (std::strcmp(value, "race") == 0) return BackendMode::race;
    return BackendMode::calibrated;
}

struct CachedPlan {
    Backend backend;
    void* pointer;
    void* workspace;
    size_t table_bytes;
    size_t workspace_bytes;
};

struct prdu_engine {
#if !defined(_WIN32)
    // libgomp retains process-wide state and is not safe to repeatedly unload.
    LibraryHandle openmp_runtime = nullptr;
    ~prdu_engine() { close_library(openmp_runtime); }
#endif
    NativeApi small;
    NativeApi fast;
    NativeApi resident;
    NativeApi workspace_api;
    NativeApi candidate_j;
    bool candidate_j_ready = false;
    int threads;
    size_t table_budget;
    size_t table_bytes = 0;
    size_t workspace_budget = size_t(32) * 1024 * 1024;
    size_t workspace_bytes = 0;
    uint64_t cache_hits = 0;
    uint64_t cache_misses = 0;
    uint64_t single_calls = 0;
    uint64_t single_fallbacks = 0;
    bool closed = false;
    std::mutex mutex;
    std::unordered_map<size_t, CachedPlan> plans;
    std::unordered_map<uint64_t, Backend> auto_policy;
    std::unordered_map<uint64_t, Backend> race_choice;
    std::list<size_t> lru;
};

static size_t transform_size(size_t length) {
    size_t size = 1;
    while (size < 2 * length - 1) size <<= 1;
    return size;
}

static size_t table_bytes(size_t transform, int simd) {
    return 4 * (transform - 1) * static_cast<size_t>(1 + (simd != 0));
}

static size_t workspace_bytes(size_t transform) {
    return 4 * transform;
}

static uint64_t policy_key(size_t transform, int threads) {
    return (static_cast<uint64_t>(transform) << 3) | static_cast<uint64_t>(threads);
}

static NativeApi& backend_api(prdu_engine* engine, Backend backend) {
    switch (backend) {
        case Backend::n089: return engine->small;
        case Backend::n0921: return engine->fast;
        case Backend::n093: return engine->resident;
        case Backend::n093_ws: return engine->workspace_api;
        case Backend::n093j: return engine->candidate_j;
    }
    std::terminate();
}

static bool load_policy(prdu_engine* engine, const std::filesystem::path& directory) {
    std::ifstream input(directory / "auto-policy.csv");
    if (!input) return true;
    std::string line;
    if (!std::getline(input, line) || line != "transform_size,threads,backend") return false;
    while (std::getline(input, line)) {
        if (line.empty()) continue;
        std::istringstream row(line);
        std::string transform_text, threads_text, backend_text, extra;
        if (!std::getline(row, transform_text, ',')
            || !std::getline(row, threads_text, ',')
            || !std::getline(row, backend_text, ',')
            || std::getline(row, extra, ',')) return false;
        try {
            size_t transform_used = 0;
            size_t threads_used = 0;
            const size_t transform = std::stoull(transform_text, &transform_used);
            const int threads = std::stoi(threads_text, &threads_used);
            if (transform_used != transform_text.size() || threads_used != threads_text.size()
                || transform < 2 || transform > (size_t(1) << 23)
                || (transform & (transform - 1)) != 0 || threads < 1 || threads > 4)
                return false;
            Backend backend;
            if (backend_text == "n089") backend = Backend::n089;
            else if (backend_text == "n0921") backend = Backend::n0921;
            else if (backend_text == "n093") backend = Backend::n093;
            else if (backend_text == "n093_ws") backend = Backend::n093_ws;
            else if (backend_text == "n093j") backend = Backend::n093j;
            else return false;
            if (!engine->auto_policy.emplace(policy_key(transform, threads), backend).second)
                return false;
        } catch (...) {
            return false;
        }
    }
    return input.eof();
}

static void destroy_plan(prdu_engine* engine, const CachedPlan& plan) {
    NativeApi& api = backend_api(engine, plan.backend);
    if (plan.workspace) api.workspace_destroy(plan.workspace);
    api.destroy(plan.pointer);
}

static bool valid_binary_input(const uint8_t* bits, size_t length) {
    if (!bits || length < 2 || length > (size_t(1) << 22) || length % 2) return false;
    size_t ones = 0;
    uint8_t invalid_symbols = 0;
    for (size_t i = 0; i < length; ++i) {
        invalid_symbols |= bits[i] & 0xfe;
        ones += bits[i] & 1;
    }
    return invalid_symbols == 0 && ones == length / 2;
}

static void* create_plan(prdu_engine* engine, Backend backend, size_t length) {
    NativeApi& api = backend_api(engine, backend);
    if (backend == Backend::n089) return api.create(static_cast<int>(length));
    return api.create_threads(static_cast<int>(length), engine->threads);
}

static int execute_plan(prdu_engine* engine, Backend backend, const void* plan,
    void* workspace, const uint8_t* bits, int length, uint32_t* output) {
    NativeApi& api = backend_api(engine, backend);
    if (backend == Backend::n093_ws) {
        return api.workspace_execute(
            plan, workspace, bits, length, output, engine->threads);
    }
    return api.execute(plan, bits, length, output, engine->threads);
}


// Carrera secuencial: mide cada brazo disponible una vez, en el orden que toca,
// y devuelve el mas rapido. Se ejecuta una sola vez por (transformada, hilos) y
// el resultado se cachea por motor. Nunca en paralelo: con recursos justos una
// carrera concurrente mide contencion, no rendimiento.
static Backend race_backend(prdu_engine* engine, size_t input_length,
                            const uint8_t* bits, uint32_t* output) {
    const Backend arms[] = {Backend::n089, Backend::n0921, Backend::n093, Backend::n093_ws};
    Backend best = Backend::n093;
    double best_ns = 0.0;
    bool have_best = false;
    for (Backend arm : arms) {
        if (arm == Backend::n093j && !engine->candidate_j_ready) continue;
        void* plan = create_plan(engine, arm, input_length);
        if (!plan) continue;
        void* scratch = nullptr;
        if (arm == Backend::n093_ws) {
            scratch = engine->workspace_api.workspace_create(static_cast<int>(input_length));
            if (!scratch) {
                destroy_plan(engine, CachedPlan{arm, plan, nullptr, 0, 0});
                continue;
            }
        }
        const CachedPlan probe{arm, plan, scratch, 0, 0};
        const int length = static_cast<int>(input_length);
        // Tres repeticiones y se toma el minimo: una sola medida la decide el ruido.
        double arm_ns = 0.0;
        bool arm_ok = true;
        if (execute_plan(engine, arm, plan, scratch, bits, length, output) != 0) {
            arm_ok = false;
        }
        for (int repetition = 0; arm_ok && repetition < 3; ++repetition) {
            const auto start = std::chrono::steady_clock::now();
            const int status = execute_plan(engine, arm, plan, scratch, bits, length, output);
            const auto stop = std::chrono::steady_clock::now();
            if (status != 0) { arm_ok = false; break; }
            const double ns =
                std::chrono::duration<double, std::nano>(stop - start).count();
            if (repetition == 0 || ns < arm_ns) arm_ns = ns;
        }
        if (arm_ok && (!have_best || arm_ns < best_ns)) {
            best_ns = arm_ns;
            best = arm;
            have_best = true;
        }
        destroy_plan(engine, probe);
    }
    return best;
}

static int execute_single(prdu_engine* engine, const uint8_t* bits, int length,
    uint32_t* output, int* native_status) {
    void* plan = engine->fast.create_threads(length, engine->threads);
    if (!plan) return PRDU_OUT_OF_MEMORY;
    const int result = engine->fast.execute(plan, bits, length, output, engine->threads);
    engine->fast.destroy(plan);
    *native_status = result;
    return result == 0 ? PRDU_OK : PRDU_NATIVE_ERROR;
}

// El candidato J es opcional: si su biblioteca no está, el motor sigue con n093.
static bool load_candidate_j(prdu_engine* engine, const std::filesystem::path& directory) {
    if (!std::filesystem::exists(directory / "libn093j.so")
        && !std::filesystem::exists(directory / "n093j.dll")) {
        return true;
    }
    const bool loaded = engine->candidate_j.load(directory, "n093j", "n093_plan_create_threads", true,
               "n093_plan_destroy", "n093_execute", "n093_simd_available");
    engine->candidate_j_ready = loaded;
    return loaded;
}

static bool load_apis(prdu_engine* engine, const std::filesystem::path& directory) {
#if !defined(_WIN32)
    engine->openmp_runtime = dlopen(
        (directory / "libgomp.so.1").c_str(), RTLD_NOW | RTLD_LOCAL | RTLD_NODELETE);
    if (!engine->openmp_runtime) return false;
#endif
    if (!(engine->small.load(directory, "n089", "n089_plan_create", false,
               "n089_plan_destroy", "n089_execute", "n089_simd_available")
        && engine->fast.load(directory, "n0921", "n0921_plan_create_threads", true,
               "n0921_plan_destroy", "n0921_execute", "n0921_simd_available")
        && engine->resident.load(directory, "n093", "n093_plan_create_threads", true,
               "n093_plan_destroy", "n093_execute", "n093_simd_available")
        && load_candidate_j(engine, directory)
        && engine->workspace_api.load(directory, "n093_workspace",
               "n093_plan_create_threads", true, "n093_plan_destroy",
               "n093_execute", "n093_simd_available"))) {
        return false;
    }
    return engine->workspace_api.bind(
            engine->workspace_api.workspace_create, "n093_workspace_create")
        && engine->workspace_api.bind(
            engine->workspace_api.workspace_destroy, "n093_workspace_destroy")
        && engine->workspace_api.bind(
            engine->workspace_api.workspace_execute, "n093_execute_ws");
}

extern "C" {

int prdu_engine_create(const char* native_directory, int requested_threads,
    int eligible_threads, size_t table_budget_bytes, prdu_engine** result) {
    if (!native_directory || !result || requested_threads < 1 || requested_threads > 4
        || eligible_threads < 1 || eligible_threads > 4
        || table_budget_bytes > size_t(128) * 1024 * 1024)
        return PRDU_INVALID_ARGUMENT;
    *result = nullptr;
    try {
        std::unique_ptr<prdu_engine> engine(new prdu_engine);
        engine->threads = std::min(requested_threads, eligible_threads);
        engine->table_budget = table_budget_bytes;
        const auto directory = std::filesystem::absolute(
            std::filesystem::u8path(native_directory));
        if (!load_apis(engine.get(), directory))
            return PRDU_NATIVE_ERROR;
        if (!load_policy(engine.get(), directory)) return PRDU_INVALID_INPUT;
        *result = engine.release();
        return PRDU_OK;
    } catch (const std::bad_alloc&) {
        return PRDU_OUT_OF_MEMORY;
    } catch (const std::filesystem::filesystem_error&) {
        return PRDU_INVALID_ARGUMENT;
    } catch (...) {
        return PRDU_INTERNAL_ERROR;
    }
}

int prdu_engine_correlate(prdu_engine* engine, const uint8_t* bits,
    size_t input_length, uint32_t* output, size_t output_capacity,
    size_t* output_length, int mode, int* native_status) {
    if (output_length) *output_length = 0;
    if (native_status) *native_status = 0;
    if (!engine || !output || !output_length || !native_status
        || mode < PRDU_MODE_AUTO || mode > PRDU_MODE_WORKSPACE)
        return PRDU_INVALID_ARGUMENT;
    if (!valid_binary_input(bits, input_length)) return PRDU_INVALID_INPUT;
    const size_t required = 2 * input_length - 1;
    if (output_capacity < required) return PRDU_RESOURCE_LIMIT;

    try {
        std::lock_guard<std::mutex> guard(engine->mutex);
        if (engine->closed) return PRDU_INVALID_ARGUMENT;

        const size_t transform = transform_size(input_length);
        const bool single_mode = mode == PRDU_MODE_SINGLE;
        Backend backend = Backend::n093;
        if (single_mode) {
            backend = Backend::n0921;
        } else if (mode == PRDU_MODE_WORKSPACE) {
            backend = Backend::n093_ws;
        } else if (mode == PRDU_MODE_AUTO) {
            const BackendMode selection = backend_mode();
            const uint64_t key = policy_key(transform, engine->threads);
            if (selection == BackendMode::race) {
                const auto chosen = engine->race_choice.find(key);
                backend = chosen != engine->race_choice.end()
                    ? chosen->second
                    : race_backend(engine, input_length, bits, output);
                if (chosen == engine->race_choice.end()) {
                    engine->race_choice.emplace(key, backend);
                }
            } else if (selection == BackendMode::fixed_small_ws && transform <= 16384) {
                // Politica fija para transformadas pequenas: la referencia deja de
                // depender del ruido de la calibracion de ese dia.
                backend = Backend::n093_ws;
            } else {
                const auto selected = engine->auto_policy.find(key);
                backend = selected == engine->auto_policy.end()
                    ? (transform <= 8192 ? Backend::n089 : Backend::n093)
                    : selected->second;
                if (backend == Backend::n093 && engine->candidate_j_ready) {
                    backend = Backend::n093j;
                }
            }
        }
        if (single_mode) {
            ++engine->single_calls;
            const int result = execute_single(engine, bits, static_cast<int>(input_length),
                output, native_status);
            if (result == PRDU_OK) *output_length = required;
            return result;
        }

        NativeApi& selected_api = backend_api(engine, backend);
        const size_t bytes = table_bytes(transform, selected_api.simd_available());
        const size_t scratch_bytes = backend == Backend::n093_ws
            ? workspace_bytes(transform) : 0;
        if (bytes > engine->table_budget
            || scratch_bytes > engine->workspace_budget) {
            if (mode == PRDU_MODE_WORKSPACE) return PRDU_RESOURCE_LIMIT;
            ++engine->single_calls;
            if (!single_mode) ++engine->single_fallbacks;
            const int result = execute_single(engine, bits, static_cast<int>(input_length),
                output, native_status);
            if (result == PRDU_OK) *output_length = required;
            return result;
        }

        const size_t key = input_length;
        auto found = engine->plans.find(key);
        if (found != engine->plans.end() && found->second.backend != backend) {
            destroy_plan(engine, found->second);
            engine->table_bytes -= found->second.table_bytes;
            engine->workspace_bytes -= found->second.workspace_bytes;
            engine->plans.erase(found);
            engine->lru.remove(key);
            found = engine->plans.end();
        }
        if (found != engine->plans.end()) {
            engine->lru.remove(key);
            engine->lru.push_back(key);
            ++engine->cache_hits;
        } else {
            while ((engine->table_bytes + bytes > engine->table_budget
                    || engine->workspace_bytes + scratch_bytes
                        > engine->workspace_budget)
                && !engine->lru.empty()) {
                const size_t oldest = engine->lru.front();
                engine->lru.pop_front();
                auto entry = engine->plans.find(oldest);
                if (entry != engine->plans.end()) {
                    destroy_plan(engine, entry->second);
                    engine->table_bytes -= entry->second.table_bytes;
                    engine->workspace_bytes -= entry->second.workspace_bytes;
                    engine->plans.erase(entry);
                }
            }
            void* pointer = create_plan(engine, backend, input_length);
            if (!pointer) return PRDU_OUT_OF_MEMORY;
            void* scratch = nullptr;
            if (backend == Backend::n093_ws) {
                scratch = engine->workspace_api.workspace_create(
                    static_cast<int>(input_length));
                if (!scratch) {
                    destroy_plan(engine, CachedPlan{backend, pointer, nullptr, 0, 0});
                    return PRDU_OUT_OF_MEMORY;
                }
            }
            const CachedPlan plan{backend, pointer, scratch, bytes, scratch_bytes};
            try {
                const auto inserted = engine->plans.emplace(key, plan);
                if (!inserted.second) {
                    destroy_plan(engine, plan);
                    return PRDU_INTERNAL_ERROR;
                }
                engine->lru.push_back(key);
            } catch (...) {
                engine->plans.erase(key);
                destroy_plan(engine, plan);
                throw;
            }
            engine->table_bytes += bytes;
            engine->workspace_bytes += scratch_bytes;
            ++engine->cache_misses;
            found = engine->plans.find(key);
        }

        const int result = execute_plan(engine, backend, found->second.pointer,
            found->second.workspace, bits, static_cast<int>(input_length), output);
        if (result != 0) {
            *native_status = result;
            return PRDU_NATIVE_ERROR;
        }
        *output_length = required;
        return PRDU_OK;
    } catch (const std::bad_alloc&) {
        return PRDU_OUT_OF_MEMORY;
    } catch (...) {
        return PRDU_INTERNAL_ERROR;
    }
}

int prdu_engine_get_stats(prdu_engine* engine, prdu_engine_stats* result) {
    if (!engine || !result) return PRDU_INVALID_ARGUMENT;
    std::lock_guard<std::mutex> guard(engine->mutex);
    result->cached_table_bytes = engine->table_bytes;
    result->table_budget_bytes = engine->table_budget;
    result->cached_plans = engine->plans.size();
    result->cache_hits = engine->cache_hits;
    result->cache_misses = engine->cache_misses;
    result->single_calls = engine->single_calls;
    result->single_fallbacks = engine->single_fallbacks;
    result->eligible_threads = engine->threads;
    result->cached_workspace_bytes = engine->workspace_bytes;
    result->workspace_budget_bytes = engine->workspace_budget;
    return PRDU_OK;
}

void prdu_engine_destroy(prdu_engine* engine) {
    if (!engine) return;
    {
        std::lock_guard<std::mutex> guard(engine->mutex);
        for (const auto& entry : engine->plans) destroy_plan(engine, entry.second);
        engine->plans.clear();
        engine->lru.clear();
        engine->table_bytes = 0;
        engine->workspace_bytes = 0;
        engine->closed = true;
    }
    delete engine;
}

const char* prdu_status_message(int status) {
    switch (status) {
    case PRDU_OK: return "success";
    case PRDU_INVALID_ARGUMENT: return "invalid argument or closed engine";
    case PRDU_INVALID_INPUT: return "input must be balanced binary bytes with an even length from 2 through 2^22";
    case PRDU_RESOURCE_LIMIT: return "output capacity or configured resource limit exceeded";
    case PRDU_OUT_OF_MEMORY: return "native plan allocation failed";
    case PRDU_NATIVE_ERROR: return "frozen native engine returned an error";
    case PRDU_INTERNAL_ERROR: return "unexpected native adapter failure";
    default: return "unknown status";
    }
}

}
