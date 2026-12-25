export PATH=/home/claude/work/cargo/bin:$PATH CARGO_HOME=/home/claude/work/cargo CARGO_TARGET_DIR=/tmp/b-3/target-g DATABASE_URL=postgresql://taekwondo:taekwondo@localhost:5433/tkd
cd /tmp/b-3/grande; s=$(date +%s.%N); taskset -c 0,1 cargo "$@" 2>&1 | grep "^error\|Finished" | head; python3 -c "import time;print('   ',round(time.time()-$s,1),'s · cargo $*')"
