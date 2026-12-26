import resource,sys,time,os
sys.path[:0]=["/tmp/p-4/repo-w2"]
if os.environ.get("DRV")=="pg8000": sys.path.append("/tmp/p-4r/pg8b")
def MB(s): pass
CPUT=time.process_time
s=open("pg2.py").read()
if os.environ.get("DRV")=="pg8000": s=s.replace("'pg8000' if W else 'psycopg'","'pg8000'")
exec(s)
asyncio.run(todo())
