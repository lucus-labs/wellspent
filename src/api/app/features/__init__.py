"""Feature routers served by the API.

Each feature lives in its own folder here, with its tests in a tests/ package,
and adds its router to this list. Routes need a signed-in session; the handler
can read it from request.state.session.
"""

from fastapi import APIRouter

from app.features.household_profile import router as household_profile_router
from app.features.pay import router as pay_router
from app.features.spending import router as spending_router

FEATURE_ROUTERS: tuple[APIRouter, ...] = (
    household_profile_router,
    pay_router,
    spending_router,
)
