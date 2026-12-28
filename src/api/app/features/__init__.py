"""Feature routers served by the API.

Each feature lives in its own folder here, with its tests in a tests/ package,
and adds its router to this list. Routes need a signed-in session; the handler
can read it from request.state.session.
"""

from fastapi import APIRouter

from app.features.setup import router as setup_router

FEATURE_ROUTERS: tuple[APIRouter, ...] = (setup_router,)
