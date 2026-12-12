#pragma once
#include "me032i.h"
#ifdef __cplusplus
extern "C" {
#endif
/* Per calling thread. tune returns 0 for I, 1 for J, -1 on failure.
   Only dense polynomial products with count=workers=1 are tuned. */
int me032k_tune(size_t n);
int me032k_choice(size_t n);
void me032k_reset(void);
int me032k_auto_batch(unsigned op,size_t n,size_t count,const int64_t* a,
    const int64_t* b,int64_t* out,IResult* rows,unsigned workers,unsigned* used);
#ifdef __cplusplus
}
#endif
