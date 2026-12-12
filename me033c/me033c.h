#pragma once
#include "me033a.h"
#ifdef __cplusplus
extern "C" {
#endif
enum {C_SPEED=0,C_ECONOMY=1};
int me033c_batch(unsigned,size_t,size_t,const int64_t*,const int64_t*,int64_t*,GResult*,unsigned,unsigned*,size_t,unsigned);
int me033c_hit(void);
size_t me033c_bytes(void);
void me033c_clear(void);
void me033c_end(void);
int me033c_restored(void);
size_t me033c_metadata(void);
#ifdef __cplusplus
}
#endif
