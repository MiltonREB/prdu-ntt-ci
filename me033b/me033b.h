#pragma once
#include "me033a.h"
#ifdef __cplusplus
extern "C" {
#endif
enum {B_SPEED=0,B_ECONOMY=1};
int me033b_batch(unsigned,size_t,size_t,const int64_t*,const int64_t*,int64_t*,GResult*,unsigned,unsigned*,size_t,unsigned);
int me033b_hit(void);
size_t me033b_bytes(void);
void me033b_clear(void);
#ifdef __cplusplus
}
#endif
