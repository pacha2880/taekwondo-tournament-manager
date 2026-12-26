import sys, os, types, hashlib, asyncio
sys.setrecursionlimit(900)
os.environ.update(CLOSING_EMAILS_WATCHER="off")
os.environ.pop("DATABASE_URL",None)
a=types.ModuleType("argon2"); e=types.ModuleType("argon2.exceptions")
for n in ("InvalidHashError","VerificationError","VerifyMismatchError","InvalidHash"): setattr(e,n,type(n,(Exception,),{})); setattr(a,n,getattr(e,n))
e.VerifyMismatchError=type("VerifyMismatchError",(e.VerificationError,),{}); a.VerifyMismatchError=e.VerifyMismatchError
class PasswordHasher:
    def __init__(s,*x,**k): pass
    def hash(s,p): r=os.urandom(8).hex(); return "$argon2id$"+r+"$"+hashlib.sha256((r+p).encode()).hexdigest()
    def verify(s,h,p):
        _,_,r,d=h.split("$")
        if hashlib.sha256((r+p).encode()).hexdigest()!=d: raise e.VerifyMismatchError()
        return True
    def check_needs_rehash(s,h): return False
a.PasswordHasher=PasswordHasher; a.exceptions=e; sys.modules["argon2"]=a; sys.modules["argon2.exceptions"]=e
import anyio.to_thread
async def directo(f,*x,abandon_on_cancel=False,cancellable=None,limiter=None): return f(*x)
anyio.to_thread.run_sync=directo
import httpx, starlette.testclient as st, fastapi.testclient as ft
from pyodide.ffi import run_sync
class T(httpx.BaseTransport):
    def __init__(s,app,raise_): s.t=httpx.ASGITransport(app=app,raise_app_exceptions=raise_)
    def handle_request(s,req):
        async def go():
            q=httpx.Request(req.method,req.url,headers=req.headers,content=req.read()); r=await s.t.handle_async_request(q); b=b"".join([c async for c in r.stream]); return r.status_code,r.headers,b
        c,h,b=run_sync(go()); return httpx.Response(c,headers=h,content=b)
class TestClient(httpx.Client):
    __test__=False
    def __init__(s,app,base_url="http://testserver",raise_server_exceptions=True,follow_redirects=True,headers=None,**k):
        s.app=app; h={"user-agent":"testclient",**(headers or {})}; super().__init__(base_url=base_url,headers=h,transport=T(app,raise_server_exceptions),follow_redirects=follow_redirects)
st.TestClient=TestClient; ft.TestClient=TestClient
import rsa as _rsa, jwt
from jwt.algorithms import Algorithm
c=types.ModuleType("cryptography"); mods=["cryptography.hazmat","cryptography.hazmat.primitives","cryptography.hazmat.primitives.asymmetric","cryptography.hazmat.primitives.asymmetric.rsa"]
sys.modules["cryptography"]=c
for n in mods: sys.modules[n]=types.ModuleType(n)
class Priv:
    def __init__(s): s.pub,s.k=_rsa.newkeys(1024)
    def public_key(s): return s.pub
sys.modules[mods[-1]].generate_private_key=lambda public_exponent,key_size: Priv()
sys.modules[mods[-2]].rsa=sys.modules[mods[-1]]
class RS256(Algorithm):
    def prepare_key(s,k): return k
    def sign(s,m,k): return _rsa.sign(m,k.k,"SHA-256")
    def verify(s,m,k,sig):
        try: return _rsa.verify(m,sig,k)=="SHA-256"
        except Exception: return False
    @staticmethod
    def to_jwk(k,as_dict=False): raise NotImplementedError
    @staticmethod
    def from_jwk(k): raise NotImplementedError
jwt.register_algorithm("RS256",RS256())
import pytest
os.chdir("/repo")
