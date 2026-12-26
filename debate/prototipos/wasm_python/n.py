import resource,sys
sys.path[:0]=["/tmp/p-4/repo-w2"]
def MB(s): print("[memoria]",s,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,"MB RSS")
exec(open("app.py").read()); asyncio.run(corre())
