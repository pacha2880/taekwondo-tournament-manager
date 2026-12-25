import re
s=open("med.py").read()
a=s.index("cases={"); b=s.index("admin={")
s=s[:a]+'''cases={"Render hoy, directa a 2,4 ms":(V310,"repo",6001),"Render hoy, pooler en modo sesión a 2,4 ms":(V310,"repo",9594)}
'''+s[b:].replace("port=9594","port=9600")
open("med2.py","w").write(s)
