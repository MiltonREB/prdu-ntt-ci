#pragma once
#include "me032g.h"
#ifdef __cplusplus
extern "C" {
#endif
int me032y_batch(unsigned,size_t,size_t,const int64_t*,const int64_t*,int64_t*,GResult*,unsigned,unsigned*,size_t);
int me032y_hit(void);
size_t me032y_bytes(void);
void me032y_clear(void);
#ifdef __cplusplus
}
#endif
