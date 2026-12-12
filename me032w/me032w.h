#pragma once
#include "me032g.h"
#ifdef __cplusplus
extern "C" {
#endif
int me032w_batch(unsigned,size_t,size_t,const int64_t*,const int64_t*,int64_t*,GResult*,unsigned,unsigned*);
int me032wf_batch(unsigned,size_t,size_t,const int64_t*,const int64_t*,int64_t*,GResult*,unsigned,unsigned*);
int me032w0_batch(unsigned,size_t,size_t,const int64_t*,const int64_t*,int64_t*,GResult*,unsigned,unsigned*);
int me032w_hit(void);
void me032w_clear(void);
#ifdef __cplusplus
}
#endif
