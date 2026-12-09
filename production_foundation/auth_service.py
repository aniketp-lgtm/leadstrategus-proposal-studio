"""Authentication business logic for the future production backend.
This module needs a transactional database repository, rate limiting, HTTPS-only
cookies and a verified Resend transport before it can be used in production.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime,timedelta,timezone
import uuid
import security

class AuthenticationError(ValueError):pass

@dataclass(frozen=True)
class AuthConfig:
 app_url:str
 verification_minutes:int=30
 reset_minutes:int=30
 session_hours:int=12
 allow_loopback_http:bool=False
 password_only:bool=False

def utcnow():return datetime.now(timezone.utc)

def validate_config(config):
 from urllib.parse import urlparse
 url=urlparse(config.app_url)
 loopback=(config.allow_loopback_http and url.scheme=='http' and url.hostname=='127.0.0.1' and url.port is not None)
 if (url.scheme!='https' and not loopback) or not url.netloc or url.username or url.password or url.query or url.fragment:
  raise ValueError('APP_URL must be a fixed HTTPS origin, except for an explicit local test.')
 if url.path not in ('','/'):raise ValueError('APP_URL must not include a path.')

class AuthService:
 """Repository methods perform their named mutation and token checks atomically."""
 def __init__(self,repo,send_email,config):
  validate_config(config);self.repo=repo;self.send=send_email;self.config=config
 def signup(self,email,password):
  email=security.normalize_company_email(email);password_hash=security.hash_password(password)
  if self.config.password_only:
   self.repo.register_password(str(uuid.uuid4()),email,password_hash)
   return 'If this address is available, your account is ready. Please sign in.'
  raw,digest=security.issue_token();expires=utcnow()+timedelta(minutes=self.config.verification_minutes)
  # Register must atomically create an unverified user and a token; it returns False on duplicate.
  created=self.repo.register(str(uuid.uuid4()),email,password_hash,digest,expires)
  if created:
   url=self.config.app_url.rstrip('/')+'/verify-email?token='+raw
   self.send(email,'Verify your LeadStrategus account',url)
  return 'If registration is available for this address, a verification email will be sent.'
 def request_verification(self,email):
  try:email=security.normalize_company_email(email)
  except ValueError:return 'If verification is needed, an email will be sent.'
  row=self.repo.user_by_email(email)
  if row and not row['email_verified']:
   raw,digest=security.issue_token();now=utcnow();expires=now+timedelta(minutes=self.config.verification_minutes)
   if self.repo.create_verification(row['id'],digest,expires,now):self.send(email,'Verify your LeadStrategus account',self.config.app_url.rstrip('/')+'/verify-email?token='+raw)
  return 'If verification is needed, an email will be sent.'
 def verify_email(self,raw):
  if not self.repo.consume_verification(security.token_hash(raw),utcnow()):raise AuthenticationError('This verification link is invalid or expired.')
  return True
 def login(self,email,password):
  try:email=security.normalize_company_email(email)
  except ValueError:raise AuthenticationError('Invalid email or password.') from None
  row=self.repo.user_by_email(email)
  valid=security.verify_password(password,row['password_hash'] if row else security.DUMMY_PASSWORD_HASH)
  if not row or (not self.config.password_only and not row['email_verified']) or not valid:raise AuthenticationError('Invalid email or password.')
  raw,digest=security.issue_token();expires=utcnow()+timedelta(hours=self.config.session_hours)
  self.repo.create_session(str(uuid.uuid4()),row['id'],digest,expires,row['password_hash'])
  return {'token':raw,'expires_at':expires,'user_id':row['id']}
 def request_reset(self,email):
  try:email=security.normalize_company_email(email)
  except ValueError:return 'If this account exists, a reset email will be sent.'
  row=self.repo.user_by_email(email)
  if row and row['email_verified']:
   raw,digest=security.issue_token();expires=utcnow()+timedelta(minutes=self.config.reset_minutes)
   self.repo.create_reset(row['id'],digest,expires)
   self.send(email,'Reset your LeadStrategus password',self.config.app_url.rstrip('/')+'/reset-password?token='+raw)
  return 'If this account exists, a reset email will be sent.'
 def reset_password(self,raw,password):
  encoded=security.hash_password(password)
  # The repository must consume the token, replace password and revoke sessions in one transaction.
  if not self.repo.consume_reset(security.token_hash(raw),encoded,utcnow()):raise AuthenticationError('This reset link is invalid or expired.')
  return True
 def logout(self,raw):
  self.repo.revoke_session(security.token_hash(raw),utcnow())
