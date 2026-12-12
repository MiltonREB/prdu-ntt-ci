#pragma once
#include "me032g.h"
#ifdef __cplusplus
extern "C" {
#endif
int me032z_batch(unsigned,size_t,size_t,const int64_t*,const int64_t*,int64_t*,GResult*,unsigned,unsigned*,size_t);
int me032z_hit(void);
unsigned me032z_block(void);
size_t me032z_bytes(void);
void me032z_clear(void);
#ifdef __cplusplus
}
#endif
