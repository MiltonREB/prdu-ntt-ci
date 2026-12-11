#include "prdu_ntt.h"

int main(void) {
    prdu_engine_stats stats = {0};
    return PRDU_OK + (int)stats.cached_plans;
}
