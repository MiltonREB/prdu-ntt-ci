#pragma once
#include "me032g.h"
#ifdef __cplusplus
extern "C" {
#endif
int me033a_batch(unsigned,size_t,size_t,const int64_t*,const int64_t*,int64_t*,GResult*,unsigned,unsigned*,size_t);
int me033a_hit(void);
int me033a_delayed(unsigned,size_t,size_t,const int64_t*,const int64_t*,int64_t*,GResult*,unsigned,unsigned*,size_t);
int me033a_vroute(void);
unsigned me033a_block(void);
size_t me033a_bytes(void);
void me033a_clear(void);
#ifdef __cplusplus
}
#endif
