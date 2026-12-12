#pragma once
#include "me032l.h"
#ifdef __cplusplus
extern "C" {
#endif
int me032m_batch(unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned workers,unsigned* used);
void me032m_reset(void);
void me032m_learn(void);
unsigned me032m_selected(void);
/* Retained array bytes of participating threads before optional release. */
size_t me032m_workspace(unsigned workers,int release);
#ifdef __cplusplus
}
#endif
