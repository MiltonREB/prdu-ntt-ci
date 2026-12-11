"""Build an isolated N093 derivative from verified frozen bytes, without editing originals."""
import argparse, hashlib, os, pathlib, subprocess, sys

def main():
 p=argparse.ArgumentParser();p.add_argument('--source',required=True,type=pathlib.Path);a=p.parse_args()
 root=a.source.resolve()/'experimental'; original=(root/'n093.cpp').read_bytes()
 assert hashlib.sha256(original).hexdigest()=='90ed8e2f6895e02ea20a294cac1844447db5b03f32c1c0800976ce705243bff1'
 src=original.decode('utf-8');start=src.index('API int n093_execute(');end=src.index('API int overlap_ntt(',start)
 fn=src[start:end];old='  std::vector<uint32_t> a(n);uint32_t m=0;';assert fn.count(old)==1
 fn=fn.replace('API int n093_execute(const void* p,','API int n093_execute_ws(const void* p,void* scratch,',1)
 fn=fn.replace(old,'  if(!scratch)return -1;\n  auto& ws=*static_cast<Workspace*>(scratch);\n  if(ws.a.size()!=n)return -1;\n  if(ws.busy.test_and_set(std::memory_order_acquire))return -7;\n  WorkspaceGuard guard{ws};auto& a=ws.a;uint32_t m=0;',1)
 old='  if(m!=uint32_t(length/2))return -3;\n  plan.dif(a,threads);';assert fn.count(old)==1
 fn=fn.replace(old,'  if(m!=uint32_t(length/2))return -3;\n  std::fill(a.begin()+length,a.end(),0);\n  plan.dif(a,threads);',1)
 extra='''
#include <atomic>
struct Workspace {std::vector<uint32_t> a;std::atomic_flag busy=ATOMIC_FLAG_INIT;explicit Workspace(size_t n):a(n){}};
struct WorkspaceGuard {Workspace& ws;~WorkspaceGuard(){ws.busy.clear(std::memory_order_release);}};
API void* n093_workspace_create(int length) noexcept {try{if(!valid_length(length))return nullptr;return new Workspace(fft_size(length));}catch(...){return nullptr;}}
API void n093_workspace_destroy(void* p) noexcept {delete static_cast<Workspace*>(p);}
'''
 path=root/'n093_workspace_experimental.cpp';path.write_text(src+'\n'+extra+fn,encoding='utf-8',newline='\n')
 win=sys.platform=='win32';flags=['-shared','-static','-static-libgcc','-static-libstdc++','-Wl,--no-insert-timestamp'] if win else ['-shared','-fPIC','-Wl,-rpath,$ORIGIN']
 subprocess.run([os.environ.get('CXX','g++'),'-std=c++17','-O3','-fopenmp',*flags,str(path),'-o',str(root/('n093_workspace.dll' if win else 'libn093_workspace.so'))],check=True)
 print('Frozen source verified; isolated workspace derivative compiled')
if __name__=='__main__':main()
