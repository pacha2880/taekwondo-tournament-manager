import resource, subprocess, sys, time
t=time.time(); r=subprocess.run([sys.executable,"-W","ignore","-m","pytest","-q","--maxfail=30","-p","no:cacheprovider",*sys.argv[1:]]).returncode
u=resource.getrusage(resource.RUSAGE_CHILDREN); print(f"salida {r}, {time.time()-t:.0f} s, {u.ru_utime:.0f} s CPU, pico {u.ru_maxrss//1024} MB")
