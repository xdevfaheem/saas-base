import secrets

from fastapi import FastAPI, Request
from sqladmin import Admin
from sqladmin.authentication import AuthenticationBackend

from app.core.config import settings
from app.db.models.audit import AuditLogAdmin
from app.db.models.file import FileAdmin
from app.db.models.org import OrganisationAdmin
from app.db.models.subscription import SubscriptionAdmin
from app.db.models.user import UserAdmin
from app.db.session import engine


# https://smithyhq.github.io/sqladmin/authentication/
class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()
        username, password = str(form["username"]), str(form["password"])

        # secrets.compare_digest avoids leaking timing information about
        # how much of the username/password prefix matched.
        valid_username = secrets.compare_digest(username, settings.ADMIN_USERNAME)
        valid_password = secrets.compare_digest(password, settings.ADMIN_PASSWORD)

        if valid_username and valid_password:
            request.session.update({"token": "iamtheadmin"})
            return True
        return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        token = request.session.get("token")
        return bool(token) and secrets.compare_digest(token, "iamtheadmin")


def setup(app: FastAPI):
    admin = Admin(
        app,
        engine,
        authentication_backend=AdminAuth(settings.SECRET_KEY),
        title=f"{settings.APP_NAME} Admin",
        debug=not settings.is_production,
    )

    # accounts
    admin.add_view(UserAdmin)
    admin.add_view(OrganisationAdmin)

    # billing
    admin.add_view(SubscriptionAdmin)

    # content
    admin.add_view(FileAdmin)

    # audit (read-only)
    admin.add_view(AuditLogAdmin)
