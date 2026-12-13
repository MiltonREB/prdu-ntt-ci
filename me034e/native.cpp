#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
using namespace std;
using Key=tuple<int,int,int>;
using Pair=array<string,2>;
void check(bool ok){if(!ok)throw runtime_error("bad profile or probe");}
Pair shortlist(int n,const string& model){
 if(n==65536)return {"RMEM2","U14"};
 check(n==1048576||n==8388608);
 return model.find("7763")!=string::npos?Pair{"Z10","W12"}:Pair{"U14","W12"};
}
double number(const string& s){
 size_t end=0;double x=stod(s,&end);check(end==s.size()&&isfinite(x));return x;
}
string fit(istream& data,int n,int op,const Pair& pair){
 array<array<double,4>,2> t{};
 array<array<double,4>,2> seed{};
 string line;
 while(getline(data,line)){
  if(line.rfind("P,",0)&&line.rfind("Q,",0))continue;
  istringstream in(line);array<string,17> f;
  for(auto& v:f)check(bool(getline(in,v,',')));
  if(number(f[1])!=n||number(f[2])!=op||number(f[16])!=1)continue;
  int j=f[0]=="Q";
  auto rep=number(f[3]);check(rep>=0&&rep<4&&rep==floor(rep));
  check(t[j][rep]==0&&number(f[14])==0&&number(f[15])==n);
  seed[j][rep]=number(f[5]);t[j][rep]=number(f[9]);check(t[j][rep]>0);
 }
 check(seed[0]==seed[1]);
 for(auto& v:t){sort(v.begin(),v.end());check(v[0]>0);}
 return pair[(t[1][1]+t[1][2])<(t[0][1]+t[0][2])];
}
int main(int argc,char** argv){
 if(argc!=3)return 1;
 // One immutable machine context per process. Four workers, 112 MiB.
 map<Key,string> cache;
 string cmd;
 cout<<"READY"<<endl;
 while(cin>>cmd && cmd!="exit"){
  int n,l,op;if(!(cin>>n>>l>>op))return 2;
  try{
   check((op==1||op==2)&&l>n/4&&l<=n/2);
   Key k{n,l,op};auto pair=shortlist(n,argv[1]);
   if(cmd=="pair"){cout<<pair[0]<<" "<<pair[1]<<endl;continue;}
   if(cmd=="fit"){
    cache.erase(k);ifstream input(argv[2]);check(bool(input));
    cache.emplace(k,fit(input,n,op,pair));
   }else check(cmd=="reuse");
   cout<<cache.at(k)<<endl;
  }catch(const exception&){cout<<"INVALID"<<endl;}
 }
}
