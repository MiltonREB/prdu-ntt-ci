#pragma once
#include <cstddef>
namespace me033n {
enum class Priority { speed, cpu };
struct Choice { int workers; std::size_t tile; };
// Caller validates power-of-two N and available CPUs >= 1.
constexpr Choice select(std::size_t n,int available,Priority mode) {
    return mode==Priority::speed && available>=4 && n>=32768
        ? Choice{4,16384} : Choice{1,65536};
}
static_assert(select(16384,4,Priority::speed).workers==1);
static_assert(select(32768,4,Priority::speed).workers==4);
static_assert(select(32768,3,Priority::speed).tile==65536);
static_assert(select(524288,4,Priority::cpu).workers==1);
}
