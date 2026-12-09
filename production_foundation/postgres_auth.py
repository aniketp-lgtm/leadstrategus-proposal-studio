"""PostgreSQL repository for the authentication service.
Pass a connection factory; each operation opens one independent transaction.
Tables are specified by production_migration/schema.sql. Not wired to HTTP yet.
"""
import uuid
from datetime import datetime,timezone

class PostgresAuthRepository:
 def __init__(self,connect,password_only=False):self.connect=connect;self.password_only=password_only
 def register_password(self,ident,email,password_hash):
  with self.connect() as conn:
   row=conn.execute('INSERT INTO app_users(id,email,password_hash,email_verified) VALUES (%s,%s,%s,%s) ON CONFLICT(email) DO NOTHING RETURNING id',(ident,email,password_hash,False)).fetchone()
   return bool(row)
 def register(self,ident,email,password_hash,digest,expires):
  with self.connect() as conn:
   row=conn.execute('INSERT INTO app_users(id,email,password_hash,email_verified) VALUES (%s,%s,%s,%s) ON CONFLICT(email) DO NOTHING RETURNING id',(ident,email,password_hash,False)).fetchone()
   if not row:return False
   conn.execute('INSERT INTO email_tokens(id,user_id,purpose,token_hash,expires_at) VALUES (%s,%s,%s,%s,%s)',(str(uuid.uuid4()),ident,'verify_email',digest,expires))
   return True
 def user_by_email(self,email):
  with self.connect() as conn:
   row=conn.execute('SELECT id,email,password_hash,email_verified FROM app_users WHERE email=%s',(email,)).fetchone()
   return dict(row) if row else None
 def consume_verification(self,digest,now):
  with self.connect() as conn:
   row=conn.execute("UPDATE email_tokens SET used_at=%s WHERE token_hash=%s AND purpose='verify_email' AND used_at IS NULL AND expires_at>%s RETURNING user_id",(now,digest,now)).fetchone()
   if not row:return False
   conn.execute('UPDATE app_users SET email_verified=%s WHERE id=%s',(True,row['user_id']))
   return True
 def create_session(self,ident,user_id,digest,expires,expected_password_hash):
  with self.connect() as conn:
   row=conn.execute('''INSERT INTO app_sessions(id,user_id,token_hash,expires_at)
    SELECT %s,id,%s,%s FROM app_users WHERE id=%s AND (email_verified=%s OR %s) AND password_hash=%s RETURNING id''',(ident,digest,expires,user_id,True,self.password_only,expected_password_hash)).fetchone()
   if not row:raise ValueError('Account credentials changed; please sign in again.')
 def create_verification(self,user_id,digest,expires,now):
  with self.connect() as conn:
   row=conn.execute('UPDATE app_users SET email=email WHERE id=%s AND email_verified=%s RETURNING id',(user_id,False)).fetchone()
   if not row:return False
   conn.execute("UPDATE email_tokens SET used_at=%s WHERE user_id=%s AND purpose='verify_email' AND used_at IS NULL",(now,user_id))
   conn.execute('INSERT INTO email_tokens(id,user_id,purpose,token_hash,expires_at) VALUES (%s,%s,%s,%s,%s)',(str(uuid.uuid4()),user_id,'verify_email',digest,expires))
   return True
 def session_user(self,digest,now):
  with self.connect() as conn:
   row=conn.execute('''SELECT u.id,u.email FROM app_sessions s JOIN app_users u ON u.id=s.user_id
    WHERE s.token_hash=%s AND s.revoked_at IS NULL AND s.expires_at>%s AND (u.email_verified=%s OR %s)''',(digest,now,True,self.password_only)).fetchone()
   return dict(row) if row else None
 def revoke_session(self,digest,now):
  with self.connect() as conn:conn.execute('UPDATE app_sessions SET revoked_at=%s WHERE token_hash=%s AND revoked_at IS NULL',(now,digest))
 def create_reset(self,user_id,digest,expires):
  with self.connect() as conn:
   # Serialize reset requests for the same user, preventing two valid new tokens.
   row=conn.execute('UPDATE app_users SET email=email WHERE id=%s AND email_verified=%s RETURNING id',(user_id,True)).fetchone()
   if not row:return
   conn.execute("UPDATE email_tokens SET used_at=%s WHERE user_id=%s AND purpose='password_reset' AND used_at IS NULL",(datetime.now(timezone.utc),user_id))
   conn.execute('INSERT INTO email_tokens(id,user_id,purpose,token_hash,expires_at) VALUES (%s,%s,%s,%s,%s)',(str(uuid.uuid4()),user_id,'password_reset',digest,expires))
 def consume_reset(self,digest,password_hash,now):
  with self.connect() as conn:
   row=conn.execute("UPDATE email_tokens SET used_at=%s WHERE token_hash=%s AND purpose='password_reset' AND used_at IS NULL AND expires_at>%s RETURNING user_id",(now,digest,now)).fetchone()
   if not row:return False
   user=row['user_id'];conn.execute('UPDATE app_users SET password_hash=%s WHERE id=%s',(password_hash,user))
   conn.execute('UPDATE app_sessions SET revoked_at=%s WHERE user_id=%s AND revoked_at IS NULL',(now,user))
   conn.execute("UPDATE email_tokens SET used_at=%s WHERE user_id=%s AND purpose='password_reset' AND used_at IS NULL",(now,user))
   return True
