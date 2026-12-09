"""FastAPI account routes for integration tests, not a deployable application.

The containing app must enforce CSRF on *all* mutations, use a durable shared
rate limiter, configure a same-origin proxy, and authorize every data route.
"""
import logging
from fastapi import APIRouter,Request,Response,HTTPException
from pydantic import BaseModel,Field
from urllib.parse import urlparse
from auth_service import AuthService,AuthenticationError
import security

log=logging.getLogger(__name__)
COOKIE='leadstrategus_session'
class Credentials(BaseModel):
 email:str=Field(min_length=1,max_length=254)
 password:str=Field(min_length=1,max_length=1024)
class Email(BaseModel):email:str=Field(min_length=1,max_length=254)
class Token(BaseModel):token:str=Field(min_length=1,max_length=256)
class PasswordReset(Token):password:str=Field(min_length=1,max_length=1024)

def make_auth_router(service:AuthService,limiter):
 router=APIRouter(prefix='/api/auth')
 allowed=service.config.app_url.rstrip('/')
 secure_cookie=urlparse(allowed).scheme=='https'
 def protect(request,kind,email=''):
  if request.headers.get('origin')!=allowed:raise HTTPException(403,'Invalid request origin.')
  if not limiter.allow(kind,request.client.host if request.client else 'unknown',email):raise HTTPException(429,'Too many attempts. Try again later.')
 def fail(exc):
  if isinstance(exc,AuthenticationError):raise HTTPException(401,str(exc))
  if isinstance(exc,ValueError):raise HTTPException(400,str(exc))
  raise exc
 @router.get('/config')
 def config():return {'password_only':service.config.password_only}
 @router.post('/signup')
 def signup(data:Credentials,request:Request):
  protect(request,'signup',data.email)
  try:return {'message':service.signup(data.email,data.password)}
  except RuntimeError:
   # Avoid disclosing whether the account exists when the mail provider fails.
   log.error('Account verification email delivery failed')
   return {'message':'If registration is available for this address, a verification email will be sent.'}
  except ValueError as e:fail(e)
 @router.post('/verification-request')
 def verification_request(data:Email,request:Request):
  protect(request,'verification-request',data.email)
  if service.config.password_only:raise HTTPException(404,'Email verification is not available yet.')
  try:return {'message':service.request_verification(data.email)}
  except RuntimeError:
   log.error('Account verification email delivery failed')
   return {'message':'If verification is needed, an email will be sent.'}
 @router.post('/verify')
 def verify(data:Token,request:Request):
  protect(request,'verify')
  if service.config.password_only:raise HTTPException(404,'Email verification is not available yet.')
  try:service.verify_email(data.token);return {'ok':True}
  except (ValueError,AuthenticationError) as e:fail(e)
 @router.post('/login')
 def login(data:Credentials,request:Request,response:Response):
  protect(request,'login',data.email)
  try:
   result=service.login(data.email,data.password)
   response.set_cookie(COOKIE,result['token'],max_age=service.config.session_hours*3600,secure=secure_cookie,httponly=True,samesite='lax',path='/')
   return {'ok':True}
  except (ValueError,AuthenticationError) as e:fail(e)
 @router.post('/reset-request')
 def reset_request(data:Email,request:Request):
  protect(request,'reset-request',data.email)
  if service.config.password_only:raise HTTPException(404,'Password recovery is not available yet.')
  try:return {'message':service.request_reset(data.email)}
  except RuntimeError:
   log.error('Password reset email delivery failed')
   return {'message':'If this account exists, a reset email will be sent.'}
 @router.post('/reset')
 def reset(data:PasswordReset,request:Request,response:Response):
  protect(request,'reset')
  if service.config.password_only:raise HTTPException(404,'Password recovery is not available yet.')
  try:service.reset_password(data.token,data.password);response.delete_cookie(COOKIE,path='/',secure=secure_cookie,httponly=True,samesite='lax');return {'ok':True}
  except (ValueError,AuthenticationError) as e:fail(e)
 @router.post('/logout')
 def logout(request:Request,response:Response):
  protect(request,'logout')
  raw=request.cookies.get(COOKIE)
  if raw:
   try:service.logout(raw)
   except ValueError:pass
  response.delete_cookie(COOKIE,path='/',secure=secure_cookie,httponly=True,samesite='lax');return {'ok':True}
 @router.get('/me')
 def me(request:Request,response:Response):
  response.headers['Cache-Control']='no-store';raw=request.cookies.get(COOKIE)
  if not raw:raise HTTPException(401,'Sign in required.')
  try:user=service.repo.session_user(security.token_hash(raw),__import__('auth_service').utcnow())
  except ValueError:user=None
  if not user:raise HTTPException(401,'Sign in required.')
  return {'user':user}
 return router
