"""Authenticated profile and signed-in password changes."""
import base64, binascii, io, warnings
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from PIL import Image, ImageOps, UnidentifiedImageError
import security
from auth_api import COOKIE

class NameInput(BaseModel):
    display_name: str = Field(max_length=100)
class PhotoInput(BaseModel):
    image_base64: str = Field(max_length=1400000)
class PasswordInput(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)

class AccountStore:
    def __init__(self, connect): self.connect = connect
    def get(self, uid):
        with self.connect() as conn:
            row=conn.execute('SELECT display_name, photo_jpeg IS NOT NULL AS has_photo FROM account_profiles WHERE user_id=%s',(uid,)).fetchone()
            return dict(row) if row else {'display_name':'','has_photo':False}
    def name(self, uid, name):
        with self.connect() as conn:
            conn.execute('INSERT INTO account_profiles(user_id,display_name) VALUES (%s,%s) ON CONFLICT (user_id) DO UPDATE SET display_name=EXCLUDED.display_name',(uid,name))
    def photo(self, uid):
        with self.connect() as conn:
            row=conn.execute('SELECT photo_jpeg FROM account_profiles WHERE user_id=%s',(uid,)).fetchone()
            return row['photo_jpeg'] if row else None
    def set_photo(self, uid, photo):
        with self.connect() as conn:
            conn.execute("INSERT INTO account_profiles(user_id,display_name,photo_jpeg) VALUES (%s,'',%s) ON CONFLICT(user_id) DO UPDATE SET photo_jpeg=EXCLUDED.photo_jpeg",(uid,photo))
    def change_password(self, uid, session_hash, old_hash, new_hash):
        now=datetime.now(timezone.utc)
        with self.connect() as conn:
            session=conn.execute('SELECT id FROM app_sessions WHERE user_id=%s AND token_hash=%s AND revoked_at IS NULL AND expires_at>%s FOR UPDATE',(uid,session_hash,now)).fetchone()
            if not session:return False
            row=conn.execute('UPDATE app_users SET password_hash=%s WHERE id=%s AND password_hash=%s RETURNING id',(new_hash,uid,old_hash)).fetchone()
            if not row:return False
            conn.execute('UPDATE app_sessions SET revoked_at=%s WHERE user_id=%s AND revoked_at IS NULL',(now,uid))
            conn.execute("UPDATE email_tokens SET used_at=%s WHERE user_id=%s AND purpose='password_reset' AND used_at IS NULL",(now,uid))
            return True

def clean_image(encoded):
    try:
        data=base64.b64decode(encoded,validate=True)
        if len(data)>1024*1024:raise ValueError('Image must be 1 MB or smaller.')
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                if image.format not in ('JPEG','PNG','WEBP'):raise ValueError('Choose a JPEG, PNG or WebP image.')
                if image.width*image.height>16_000_000:raise ValueError('Image dimensions are too large.')
                image=ImageOps.exif_transpose(image).convert('RGB');image.thumbnail((512,512))
                out=io.BytesIO();image.save(out,format='JPEG',quality=85,optimize=True)
                return out.getvalue()
    except ValueError:raise
    except (binascii.Error,UnidentifiedImageError,OSError,Image.DecompressionBombError,Image.DecompressionBombWarning):raise ValueError('Invalid or unsupported image.') from None

def make_account_settings_router(service, limiter, store):
    router=APIRouter(prefix='/api/account')
    def current(req):
        raw=req.cookies.get(COOKIE)
        try:user=service.repo.session_user(security.token_hash(raw),datetime.now(timezone.utc)) if raw else None
        except ValueError:user=None
        if not user:raise HTTPException(401,'Sign in required.')
        return user
    def mutation(req,kind):
        if req.headers.get('origin') != service.config.app_url.rstrip('/'):raise HTTPException(403,'Invalid request origin.')
        user=current(req)
        if not limiter.allow(kind,req.client.host if req.client else 'unknown',user['email']):raise HTTPException(429,'Too many attempts. Try again later.')
        return user
    @router.get('/profile')
    def profile(request:Request):
        user=current(request);return {'email':user['email'],**store.get(user['id'])}
    @router.put('/profile')
    def update_name(data:NameInput,request:Request):
        user=mutation(request,'profile-update');name=data.display_name.strip()
        if any(ord(x)<32 for x in name):raise HTTPException(400,'Display name contains invalid characters.')
        store.name(user['id'],name);return {'ok':True}
    @router.get('/photo')
    def get_photo(request:Request):
        photo=store.photo(current(request)['id'])
        if not photo:raise HTTPException(404,'No profile picture.')
        return Response(bytes(photo),media_type='image/jpeg',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
    @router.put('/photo')
    def put_photo(data:PhotoInput,request:Request):
        user=mutation(request,'profile-photo')
        try:photo=clean_image(data.image_base64)
        except ValueError as e:raise HTTPException(400,str(e)) from None
        store.set_photo(user['id'],photo);return {'ok':True}
    @router.delete('/photo')
    def delete_photo(request:Request):
        user=mutation(request,'profile-photo');store.set_photo(user['id'],None);return {'ok':True}
    @router.post('/password')
    def change_password(data:PasswordInput,request:Request,response:Response):
        user=mutation(request,'change-password');row=service.repo.user_by_email(user['email'])
        if not row or not security.verify_password(data.current_password,row['password_hash']):raise HTTPException(400,'Current password is incorrect.')
        try:new_hash=security.hash_password(data.new_password)
        except ValueError as e:raise HTTPException(400,str(e)) from None
        if not store.change_password(user['id'],security.token_hash(request.cookies.get(COOKIE)),row['password_hash'],new_hash):raise HTTPException(409,'Password changed elsewhere. Sign in again.')
        response.delete_cookie(COOKIE,path='/',secure=service.config.app_url.startswith('https://'),httponly=True,samesite='lax')
        return {'ok':True}
    return router
