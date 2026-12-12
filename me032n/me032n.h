#pragma once
#include "me032m.h"
#ifdef __cplusplus
extern "C" {
#endif
/* As M. workers is a ceiling, used reports the actual team. */
int me032n_batch(unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned workers,unsigned* used);
/* N internal arrays on this calling thread only. */
size_t me032n_workspace(int release);
#ifdef __cplusplus
}
#endif
