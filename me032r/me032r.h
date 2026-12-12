#pragma once
#include "me032p_policy.h"
#ifdef __cplusplus
extern "C" {
#endif
enum { R_SPEED=0, R_EFFICIENCY=1, R_BALANCED=2 };
void me032r_reset(void);
/* Route for the next call with unchanged parameters. -1 learning, 0 P0, 1 J. */
int me032r_choice(void);
int me032r_batch(unsigned mode,unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned cap,unsigned* used);
#ifdef __cplusplus
}
#endif
