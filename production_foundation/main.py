"""ASGI entry point; environment and schema must be configured first."""
from application import Settings,create_application
app=create_application(Settings.from_environment())
