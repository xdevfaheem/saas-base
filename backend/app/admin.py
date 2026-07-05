from fastapi import FastAPI, Request
from sqladmin import Admin
from sqladmin.authentication import AuthenticationBackend

from app.core.config import settings
from app.db.models.user import UserAdmin
from app.db.session import engine


# https://smithyhq.github.io/sqladmin/authentication/
class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()
        username, password = str(form["username"]), str(form["password"])
        if username == settings.ADMIN_USERNAME and password == settings.ADMIN_PASSWORD:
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


def setup(app: FastAPI):
    admin = Admin(
        app,
        engine,
        authentication_backend=AdminAuth(settings.SECRET_KEY),
    )
    admin.add_view(UserAdmin)
