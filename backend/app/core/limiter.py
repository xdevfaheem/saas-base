from slowapi import Limiter

from app.api.deps import get_client_ip

# https://slowapi.readthedocs.io/en/latest/examples/#use-redis-as-backend-for-the-limiter
# https://limits.readthedocs.io/en/stable/storage.html#async-storage
limiter = Limiter(
    key_func=get_client_ip,
    headers_enabled=True,
)
