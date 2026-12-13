from pathlib import Path
import subprocess,sys
root=Path(sys.argv[1]).resolve()
script=(root/'me033t/run.sh').read_text().split('g++ -std=')[0]
script=script.replace('cd "$(dirname "$0")/.."', 'cd "$1"').replace('if [[ ${1:-local} != local ]]; then','if false; then')
script+="""
sed -i '/^int main(/,$d' bench.cpp
cat "$2/all_tables.cpp" >>bench.cpp
g++ -std=c++17 -O3 -fopenmp -mavx2 -Ideps -I"$src/../me033i" bench.cpp -o check
./check > "$2/all_tables.csv"
"""
subprocess.run(['bash','-c',script,'tables',str(root),str(Path.cwd())],check=True)
