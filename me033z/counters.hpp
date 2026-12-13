#pragma once
#include <linux/perf_event.h>
#include <sys/syscall.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <cerrno>
// Optional per-process events, including subsequently created OpenMP threads.
struct Counter {
 int fd;
 explicit Counter(unsigned event){
   perf_event_attr a{};
   a.type=PERF_TYPE_HARDWARE;a.size=sizeof(a);a.config=event;
   a.exclude_kernel=1;a.exclude_hv=1;a.inherit=1;a.disabled=1;
   fd=int(syscall(SYS_perf_event_open,&a,0,-1,-1,0));
   if(fd<0)std::cout<<"COUNTER "<<event<<" unavailable errno "<<errno<<"\n";
 }
 void start(){
  if(fd>=0 && (ioctl(fd,PERF_EVENT_IOC_RESET,0)<0||ioctl(fd,PERF_EVENT_IOC_ENABLE,0)<0)){close(fd);fd=-1;}
 }
 long long stop(){
  long long v=-1;
  if(fd<0||ioctl(fd,PERF_EVENT_IOC_DISABLE,0)<0||read(fd,&v,sizeof(v))!=sizeof(v))return -1;
  return v;
 }
 ~Counter(){if(fd>=0)close(fd);}
};
