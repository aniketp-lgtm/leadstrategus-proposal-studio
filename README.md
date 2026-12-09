# LeadStrategus Proposal Studio — Render staging candidate

Source code and company branding only. Keep this repository private.

Do not add client documents, SQLite databases, backups, .env files, API keys, Neon URLs or licences to Git.
The service is not deployed or production-ready. Before exposing it, check the reverse-proxy rate limiting,
password-only signup access, interrupted generation behavior, live PostgreSQL integration, and PDF export on Render.

The candidate targets Render's free web service, Python 3.13.5, and a separately configured Neon staging database.
Set APP_URL to the final HTTPS origin, DATABASE_URL, ANTHROPIC_API_KEY and CLAUDE_MODEL privately in Render.
Set SERPAPI_API_KEY privately only if research is needed. AUTH_MODE=password_only disables email verification
and password recovery; anyone can sign up with an @leadstrategus.com address until verification is enabled.
The app stores draft and upload data in PostgreSQL. In-progress generation may be interrupted by a service restart.
A free instance has no persistent disk. Test Aspose on Render and verify licensing before use.
