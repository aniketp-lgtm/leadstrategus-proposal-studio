"""Durable fixed-window auth throttling. Caller must supply a trusted client IP."""
import hashlib,hmac
from datetime import datetime,timezone,timedelta

class PostgresRateLimiter:
 LIMITS={'signup':(5,3),'verification-request':(8,3),'login':(20,8),'reset-request':(8,3),'reset':(15,0),'verify':(15,0),'logout':(60,0)}
 LIMITS.update({'change-password':(20,8),'profile-update':(60,30),'profile-photo':(30,15)})
 def __init__(self,connect,secret,window_minutes=15):
  if not isinstance(secret,bytes) or len(secret)<32:raise ValueError('Rate-limit secret must have at least 32 bytes.')
  self.connect=connect;self.secret=secret;self.window=timedelta(minutes=window_minutes)
 def _key(self,kind,scope,value):
  return hmac.new(self.secret,(kind+'\0'+scope+'\0'+value.strip().lower()).encode(),hashlib.sha256).hexdigest()
 def allow(self,kind,ip,email=''):
  if kind not in self.LIMITS:raise ValueError('Unknown rate-limit category.')
  ip_limit,email_limit=self.LIMITS[kind];now=datetime.now(timezone.utc);cutoff=now-self.window
  rules=[(self._key(kind,'ip',ip),ip_limit)]
  if email and email_limit:rules.append((self._key(kind,'email',email),email_limit))
  allowed=True
  with self.connect() as conn:
   for key,limit in rules:
    row=conn.execute('''INSERT INTO auth_rate_limits(key,window_started,attempts) VALUES (%s,%s,1)
     ON CONFLICT(key) DO UPDATE SET
      attempts=CASE WHEN auth_rate_limits.window_started<=%s THEN 1 ELSE auth_rate_limits.attempts+1 END,
      window_started=CASE WHEN auth_rate_limits.window_started<=%s THEN %s ELSE auth_rate_limits.window_started END
     RETURNING attempts''',(key,now,cutoff,cutoff,now)).fetchone()
    if row['attempts']>limit:allowed=False
  return allowed
