#include "prdu_ntt.h"

#include <algorithm>
#include <cstdint>
#include <cstring>
#include <iostream>

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    prdu_engine* engine = nullptr;
    int status = prdu_engine_create(argv[1], 2, 1, 128u * 1024u * 1024u, &engine);
    if (status != PRDU_OK || !engine) return 3;

    const uint8_t bits[] = {0, 1};
    uint32_t output[3] = {};
    size_t output_length = 0;
    int native_status = 0;
    status = prdu_engine_correlate(engine, bits, 2, output, 3,
        &output_length, PRDU_MODE_AUTO, &native_status);
    if (status != PRDU_OK || output_length != 3
        || output[0] != 0 || output[1] != 0 || output[2] != 1) {
        prdu_engine_destroy(engine);
        return 4;
    }

    status = prdu_engine_correlate(engine, bits, 2, output, 2,
        &output_length, PRDU_MODE_AUTO, &native_status);
    if (status != PRDU_RESOURCE_LIMIT) {
        prdu_engine_destroy(engine);
        return 5;
    }

    const uint8_t unbalanced[] = {0, 0};
    status = prdu_engine_correlate(engine, unbalanced, 2, output, 3,
        &output_length, PRDU_MODE_AUTO, &native_status);
    if (status != PRDU_INVALID_INPUT) {
        prdu_engine_destroy(engine);
        return 6;
    }

    const uint8_t invalid_symbols[] = {0, 2};
    status = prdu_engine_correlate(engine, invalid_symbols, 2, output, 3,
        &output_length, PRDU_MODE_AUTO, &native_status);
    if (status != PRDU_INVALID_INPUT) {
        prdu_engine_destroy(engine);
        return 12;
    }

    prdu_engine_stats stats = {};
    status = prdu_engine_get_stats(engine, &stats);
    if (status != PRDU_OK || stats.eligible_threads != 1
        || stats.cached_table_bytes > stats.table_budget_bytes) {
        prdu_engine_destroy(engine);
        return 7;
    }

    const uint8_t bits6[] = {0, 0, 0, 1, 1, 1};
    const uint8_t bits8[] = {0, 0, 0, 0, 1, 1, 1, 1};
    uint32_t output6[11] = {};
    uint32_t output8[15] = {};
    uint32_t single8[15] = {};
    uint32_t workspace8[15] = {};
    uint32_t workspace8_reused[15] = {};
    status = prdu_engine_correlate(engine, bits6, 6, output6, 11,
        &output_length, PRDU_MODE_AUTO, &native_status);
    if (status != PRDU_OK || output_length != 11) {
        prdu_engine_destroy(engine);
        return 8;
    }
    status = prdu_engine_correlate(engine, bits8, 8, output8, 15,
        &output_length, PRDU_MODE_AUTO, &native_status);
    if (status != PRDU_OK || output_length != 15) {
        prdu_engine_destroy(engine);
        return 9;
    }
    status = prdu_engine_correlate(engine, bits8, 8, single8, 15,
        &output_length, PRDU_MODE_SINGLE, &native_status);
    if (status != PRDU_OK || output_length != 15
        || !std::equal(output8, output8 + 15, single8)) {
        prdu_engine_destroy(engine);
        return 10;
    }
    status = prdu_engine_correlate(engine, bits8, 8, workspace8, 15,
        &output_length, PRDU_MODE_WORKSPACE, &native_status);
    if (status != PRDU_OK || output_length != 15
        || !std::equal(output8, output8 + 15, workspace8)) {
        prdu_engine_destroy(engine);
        return 13;
    }
    status = prdu_engine_correlate(engine, bits8, 8, workspace8_reused, 15,
        &output_length, PRDU_MODE_WORKSPACE, &native_status);
    if (status != PRDU_OK || output_length != 15
        || !std::equal(output8, output8 + 15, workspace8_reused)) {
        prdu_engine_destroy(engine);
        return 16;
    }
    status = prdu_engine_get_stats(engine, &stats);
    if (status != PRDU_OK || stats.cached_plans != 3
        || stats.cache_hits == 0
        || stats.cached_workspace_bytes == 0
        || stats.cached_workspace_bytes > stats.workspace_budget_bytes) {
        prdu_engine_destroy(engine);
        return 11;
    }

    prdu_engine_destroy(engine);
    for (int cycle = 0; cycle < 32; ++cycle) {
        engine = nullptr;
        status = prdu_engine_create(argv[1], 1, 1, 128u * 1024u * 1024u, &engine);
        if (status != PRDU_OK || !engine) return 14;
        status = prdu_engine_correlate(engine, bits, 2, output, 3,
            &output_length, PRDU_MODE_WORKSPACE, &native_status);
        prdu_engine_destroy(engine);
        if (status != PRDU_OK || output_length != 3
            || output[0] != 0 || output[1] != 0 || output[2] != 1) {
            return 15;
        }
    }

    std::cout << "native ABI checks PASS\n";
    return 0;
}
