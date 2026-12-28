from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.routes import router as auth_router
from app.chat.routes import router as chat_router
from app.config import get_settings, parse_networks
from app.core.home_network import HomeNetworkOnly
from app.db import get_session
from app.discord.routes import router as discord_router
from app.network.routes import router as network_router
from app.network.settings import router as network_settings_router

settings = get_settings()
app = FastAPI(title=settings.app_name)
app.add_middleware(
    HomeNetworkOnly,
    allowed=parse_networks(settings.allowed_client_networks),
    trusted_proxies=parse_networks(settings.trusted_proxy_networks),
)
app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(network_settings_router)
app.include_router(network_router)
app.include_router(discord_router)


@app.get("/healthz")
def healthz(session: Session = Depends(get_session)) -> dict[str, str]:
    """Healthy only when the database answers — a half-started stack is not healthy."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database unreachable") from error
    return {"status": "ok"}
