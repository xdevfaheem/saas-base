from fastapi import Request
from slowapi import Limiter


def client_ip_addr(request: Request) -> str:

    # ip adress of the client
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        ip = forwarded.split(",")[0]
    elif request.client:
        ip = request.client.host
    else:
        ip = "127.0.0.1"
    return ip


# https://slowapi.readthedocs.io/en/latest/examples/#use-redis-as-backend-for-the-limiter
# https://limits.readthedocs.io/en/stable/storage.html#async-storage
limiter = Limiter(
    key_func=client_ip_addr,
    headers_enabled=True,
)
