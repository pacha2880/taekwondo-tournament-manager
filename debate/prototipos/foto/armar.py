import sys, statistics
sys.path[:0]=["/home/claude/taekwondo-tournament-manager","/tmp/a-2"]
import foto as F, app.main
for i in range(25): F.build(5)
w=F.STATS["ms"][5:]
print("fotos",len(w),"cpu ms p50",statistics.median(x[0] for x in w),"total ms p50",statistics.median(x[1] for x in w),"max",max(x[1] for x in w),"sql por foto",F.STATS["sql"]/25)
