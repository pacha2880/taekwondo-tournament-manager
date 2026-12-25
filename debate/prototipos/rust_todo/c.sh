export PATH=/home/claude/work/cargo/bin:$PATH CARGO_HOME=/home/claude/work/cargo CARGO_TARGET_DIR=/tmp/b-3/target DATABASE_URL=postgresql://taekwondo:taekwondo@localhost:5433/tkd
cd /tmp/b-3/rs; s=$(date +%s.%N); cargo "$@" 2>&1 | grep -v "Compiling\|Download\|Locking\|Adding" | head -${L:-90}; e=$(date +%s.%N); echo "segundos: $(echo "$e - $s" | bc 2>/dev/null || python3 -c "print($e-$s)")"
