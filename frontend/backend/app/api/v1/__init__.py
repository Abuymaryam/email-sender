from fastapi import APIRouter

from app.api.v1 import auth, campaigns, dashboard, logs, public, recipients, sender_accounts, settings_suppression, templates

api_router = APIRouter(prefix="/api/v1")
for module in (auth, sender_accounts, templates, recipients, campaigns, dashboard, logs, settings_suppression, public):
    api_router.include_router(module.router)
