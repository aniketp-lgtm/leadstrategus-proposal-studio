"""Integration harness for account and workspace APIs.

This deliberately does not mount the legacy application. It is not a deployable
production entry point: other generation operations and UI
routes still need authorization-aware PostgreSQL implementations. Instantiate
with a configured auth service, workspace store and durable limiter in tests.
"""
from fastapi import FastAPI
from auth_api import make_auth_router
from workspace_api import make_workspace_router
from reference_api import make_reference_router
from job_api import make_job_router
from export_api import make_export_router
from file_api import make_file_router


def create_staging_app(auth_service, workspace_store, limiter, reference_store=None, job_store=None, job_runner=None, pdf_converter=None, file_store=None):
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    app.include_router(make_auth_router(auth_service,limiter))
    app.include_router(make_workspace_router(auth_service,workspace_store))
    app.include_router(make_export_router(auth_service,workspace_store,pdf_converter))
    if reference_store is not None:
        app.include_router(make_reference_router(auth_service,reference_store))

    if job_store is not None and job_runner is not None and reference_store is not None:
        app.include_router(make_job_router(auth_service,job_store,job_runner,reference_store,workspace_store))

    if file_store is not None:
        app.include_router(make_file_router(auth_service,file_store))

    @app.middleware('http')
    async def disable_api_caching(request,call_next):
        response=await call_next(request)
        if request.url.path.startswith('/api/'):
            response.headers['Cache-Control']='no-store'
        return response
    return app
