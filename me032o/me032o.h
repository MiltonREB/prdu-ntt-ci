#pragma once
#include "me032n.h"
#ifdef __cplusplus
extern "C" {
#endif
int me032o_batch(unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned workers,unsigned* used);
/* Calling thread. 0 restores the default. Invalid settings return 1. */
int me032o_block(unsigned positions);
/* 1 forces shared arrays for large batches. 0 restores automatic selection. */
int me032o_compact(int enable);
size_t me032o_workspace(int release);
#ifdef __cplusplus
}
#endif
