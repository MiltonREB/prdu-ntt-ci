#pragma once
#include "me032i.h"
#ifdef __cplusplus
extern "C" {
#endif
#define ME032L_BYTES 64
/* One active series per thread. Optional record has exactly 64 bytes.
   begin returns -1 invalid length, 0 default, 1 learning, 2 restored. */
int me032l_begin(size_t n,size_t expected,const unsigned char* record);
int me032l_export(unsigned char* record);
int me032l_choice(void); /* -1 learning, 0 I, 1 J2 */
int me032l_batch(unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned workers,unsigned* used);
#ifdef __cplusplus
}
#endif
