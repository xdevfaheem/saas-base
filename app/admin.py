from fastapi import FastAPI, Request
from sqladmin import Admin
from sqladmin.authentication import AuthenticationBackend

from app.core.config import ADMIN_PASSWORD, ADMIN_USERNAME, SECRET_KEY
from app.db.engine import engine as db_engine
from app.db.models.user import UserAdmin


class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()
        username, password = str(form["username"]), str(form["password"])
        if username == ADMIN_USERNAME & password == ADMIN_PASSWORD:
            request.session.update({"token": "iamtheadmin"})
            return True
        else:
            return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        token = request.session.get("token")
        if token and token == "iamtheadmin":
            return True
        else:
            return False


def setup_admin(app: FastAPI):
    admin = Admin(
        app,
        engine=db_engine,
        title="Admin UI",
        authentication_backend=AdminAuth(SECRET_KEY),
    )
    admin.add_view(UserAdmin)
