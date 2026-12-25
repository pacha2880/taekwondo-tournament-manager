import sys
sys.path[:0] = ["/home/claude/taekwondo-tournament-manager"]
import fastapi.routing
from fastapi import Response
from app import auth
from app.database import get_db, get_session_factory
from app.main import app
from app.models import TeamRole
from app.services import team
async def ok(**_): return Response("ok")
fastapi.routing.run_endpoint_function = ok
app.dependency_overrides.update({
    auth.require_user: lambda: team.CurrentUser("admin", frozenset(TeamRole)), auth.require_account: lambda: None, auth.is_admin_request: lambda: True,
    get_db: lambda: None, get_session_factory: lambda: None})
