"""Security primitives for the planned production backend; not an HTTP server."""
from __future__ import annotations
import base64,hashlib,hmac,secrets

# OWASP scrypt configuration: N=2^14, r=8, p=5, 16-byte random salt.
_N,_R,_P=2**14,8,5
# Constant dummy hash prevents skipping the password work for unknown accounts.
DUMMY_PASSWORD_HASH='scrypt$16384$8$5$AAAAAAAAAAAAAAAAAAAAAA==$4wQXyQ1KgTIg-QbJJCkUWTQ60MiqIboeLETM575EQWo='

def hash_password(password:str)->str:
 if not isinstance(password,str) or len(password)<8:raise ValueError('Password must contain at least 8 characters.')
 if len(password.encode('utf-8'))>1024:raise ValueError('Password is too long.')
 salt=secrets.token_bytes(16)
 digest=hashlib.scrypt(password.encode('utf-8'),salt=salt,n=_N,r=_R,p=_P,dklen=32,maxmem=64*1024*1024)
 return 'scrypt$16384$8$5$'+base64.urlsafe_b64encode(salt).decode()+'$'+base64.urlsafe_b64encode(digest).decode()

def verify_password(password:str,encoded:str)->bool:
 try:
  scheme,n,r,p,salt,digest=encoded.split('$')
  # Reject unsupported parameters rather than processing attacker-controlled work factors.
  if (scheme,int(n),int(r),int(p))!=('scrypt',_N,_R,_P):return False
  salt=base64.b64decode(salt,altchars=b'-_',validate=True);expected=base64.b64decode(digest,altchars=b'-_',validate=True)
  if len(salt)!=16 or len(expected)!=32 or len(password.encode('utf-8'))>1024:return False
  actual=hashlib.scrypt(password.encode('utf-8'),salt=salt,n=_N,r=_R,p=_P,dklen=32,maxmem=64*1024*1024)
  return hmac.compare_digest(actual,expected)
 except (ValueError,TypeError,UnicodeError,AttributeError):return False

def issue_token()->tuple[str,str]:
 raw=secrets.token_urlsafe(32)
 return raw,token_hash(raw)

def token_hash(raw:str)->str:
 if not isinstance(raw,str) or not raw or len(raw)>256:raise ValueError('Invalid token.')
 return hashlib.sha256(raw.encode('utf-8')).hexdigest()

def normalize_company_email(email:str)->str:
 if not isinstance(email,str) or len(email)>254:raise ValueError('Invalid email address.')
 email=email.strip().lower()
 if email.count('@')!=1:raise ValueError('Invalid email address.')
 local,domain=email.split('@')
 if not local or len(local)>64 or domain!='leadstrategus.com' or any(c.isspace() for c in email):
  raise ValueError('A LeadStrategus company email address is required.')
 return email
