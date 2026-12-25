import sys; sys.path[:0]=["/home/claude/taekwondo-tournament-manager"]
from app.main import app
import collections
print(collections.Counter(type(r).__name__ for r in app.routes)); r=app.routes[-3]; print(type(r), [k for k in vars(r)][:30] if hasattr(r,'__dict__') else dir(r))
from app.api import clubs
print(type(clubs.router.routes[0]))
