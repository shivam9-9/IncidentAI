#!/usr/bin/env python3
"""Entry point for running the IncidentAI agent service."""

import uvicorn

from app.config import settings

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        # Production: use multiple workers when not in debug mode
        workers=1 if settings.debug else None,
        access_log=True,
        log_level="debug" if settings.debug else "info",
        # Forward real client IPs when running behind nginx
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
