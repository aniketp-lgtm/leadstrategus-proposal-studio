"""Application assembly for integration and deployment review.

This does not create database tables or deploy anything. Production requires a
separate real PostgreSQL, proxy, provider and security validation before use.
"""
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse,parse_qs
import os
from fastapi.responses import FileResponse,JSONResponse
from auth_service import AuthService,AuthConfig,validate_config
from postgres_auth import PostgresAuthRepository
from postgres_rate_limit import PostgresRateLimiter
from resend_mail import create_sender
from workspace_store import WorkspaceStore
from reference_store import ReferenceStore
from job_store import JobStore
from job_service import JobRunner
from file_api import FileStore
from generation_providers import ClaudeProvider,SerpProvider
from staging_app import create_staging_app
from request_limits import RequestLimitMiddleware
from account_settings import AccountStore, make_account_settings_router

ROOT=Path(__file__).resolve().parent
FRONTEND=ROOT.parent/'production_frontend'
@dataclass(frozen=True)
class Settings:
 app_url:str;database_url:str;rate_limit_secret:str;anthropic_key:str;claude_model:str
 resend_key:str;resend_from:str;serp_key:str='';output_tokens:int=64000;password_only:bool=False

 def __post_init__(self):
  validate_config(AuthConfig(self.app_url))
  db=urlparse(self.database_url)
  if db.scheme not in ('postgres','postgresql') or not db.hostname:raise ValueError('DATABASE_URL must be a PostgreSQL connection URL.')
  if (parse_qs(db.query).get('sslmode') or [''])[0] not in ('require','verify-ca','verify-full'):
   raise ValueError('DATABASE_URL must specify sslmode=require or stronger.')
  if len(self.rate_limit_secret.encode('utf-8'))<32:raise ValueError('RATE_LIMIT_SECRET must have at least 32 bytes.')
  if not all((self.anthropic_key,self.claude_model)) or (not self.password_only and not all((self.resend_key,self.resend_from))):
   raise ValueError('Claude and, in verified mode, Resend configuration are required.')
  if not 1024<=self.output_tokens<=64000:raise ValueError('CLAUDE_MAX_OUTPUT_TOKENS must be between 1024 and 64000.')
 @classmethod
 def from_environment(cls):
  mode=os.environ.get('AUTH_MODE','verified')
  if mode not in ('verified','password_only'):raise ValueError('AUTH_MODE must be verified or password_only.')
  return cls(app_url=os.environ.get('APP_URL',''),database_url=os.environ.get('DATABASE_URL',''),
   rate_limit_secret=os.environ.get('RATE_LIMIT_SECRET',''),anthropic_key=os.environ.get('ANTHROPIC_API_KEY',''),
   claude_model=os.environ.get('CLAUDE_MODEL',''),resend_key=os.environ.get('RESEND_API_KEY',''),
   resend_from=os.environ.get('RESEND_FROM_EMAIL',''),serp_key=os.environ.get('SERPAPI_API_KEY',''),
   output_tokens=int(os.environ.get('CLAUDE_MAX_OUTPUT_TOKENS','64000')),
   password_only=mode=='password_only')

def create_application(settings, *, connect=None, sender=None, claude=None, research=None, limiter=None, pdf_converter=None, runner_factory=None):
 if connect is None:
  try:
   import psycopg
   from psycopg.rows import dict_row
  except ImportError:raise RuntimeError('Install psycopg 3 before running the app.') from None
  def connect():return psycopg.connect(settings.database_url,row_factory=dict_row,connect_timeout=15)
 repo=PostgresAuthRepository(connect,settings.password_only)
 email_sender=sender if sender is not None else ((lambda *args:None) if settings.password_only else create_sender(settings.resend_key,settings.resend_from))
 auth=AuthService(repo,email_sender,AuthConfig(settings.app_url,password_only=settings.password_only))
 limiter=limiter or PostgresRateLimiter(connect,settings.rate_limit_secret.encode('utf-8'))
 workspace=WorkspaceStore(connect,settings.password_only);reference=ReferenceStore(connect);jobs=JobStore(connect);files=FileStore(connect)
 if claude is None:claude=ClaudeProvider(settings.anthropic_key,settings.claude_model)
 if research is None:research=SerpProvider(settings.serp_key)
 runner=(runner_factory or JobRunner)(jobs,reference,claude,research,output_tokens=settings.output_tokens)
 app=create_staging_app(auth,workspace,limiter,reference,jobs,runner,pdf_converter,files)
 app.include_router(make_account_settings_router(auth,limiter,AccountStore(connect)))
 app.add_middleware(RequestLimitMiddleware)
 app.state.job_runner=runner
 allowed=settings.app_url.rstrip('/')
 @app.middleware('http')
 async def headers_and_origin(request,call_next):
  if request.url.path.startswith('/api/') and request.method not in ('GET','HEAD','OPTIONS') and request.headers.get('origin')!=allowed:
   return JSONResponse({'detail':'Invalid request origin.'},status_code=403)
  response=await call_next(request)
  response.headers['X-Content-Type-Options']='nosniff';response.headers['X-Frame-Options']='DENY'
  response.headers['Referrer-Policy']='no-referrer';response.headers['Cache-Control']='no-store'
  response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
  return response
 @app.get('/healthz',include_in_schema=False)
 def health():return {'ok':True}
 @app.get('/',include_in_schema=False)
 @app.get('/verify-email',include_in_schema=False)
 @app.get('/reset-password',include_in_schema=False)
 def index():return FileResponse(FRONTEND/'index.html')
 @app.get('/{asset}',include_in_schema=False)
 def asset(asset:str):
  if asset not in {'app.js','production_shell.js','style.css','brand_theme.css','brand_theme.js','account_settings.js','logo.jpg','symbol.png'}:return JSONResponse({'detail':'Not found.'},status_code=404)
  return FileResponse(FRONTEND/asset)
 return app
