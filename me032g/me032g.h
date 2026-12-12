#pragma once
#include <stdint.h>
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
enum { G_AUTO=0, G_POLY=1, G_CROSS=2 };
typedef struct { int status; uint32_t route; } GResult;
/* Contiguous disjoint arrays, count independent rows, n signed inputs per row,
   2*n-1 signed outputs per row. b must be null for autocorrelation.
   workers is a ceiling of 1, 2 or 4. Return 1 on invalid layout, 2 for any
   failed row (other rows may succeed), 0 on success. */
int me032g_batch(unsigned op,size_t n,size_t count,const int64_t* a,
                 const int64_t* b,int64_t* out,GResult* rows,
                 unsigned workers,unsigned* used);
#ifdef __cplusplus
}
#endif
