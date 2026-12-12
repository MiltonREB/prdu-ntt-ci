#pragma once
#include "me032o.h"
#ifdef __cplusplus
extern "C" {
#endif
enum { PRDU_SPEED=0,PRDU_MEMORY=1,PRDU_BALANCED=2 };
int prdu_p_batch(unsigned mode,unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned workers,unsigned* used);
void prdu_p_reset(void);
#ifdef __cplusplus
}
#endif
