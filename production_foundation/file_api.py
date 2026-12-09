"""Private proposal-upload downloads, scoped to proposal access."""
import re
from uuid import UUID
from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import Response
from auth_api import COOKIE
from auth_service import utcnow
import security

class FileStore:
 def __init__(self,connect):self.connect=connect
 def list(self,user_id,proposal_id):
  with self.connect() as c:
   ok=c.execute('''SELECT p.id FROM proposals p WHERE p.id=%s AND
    (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=p.workspace_id AND m.user_id=%s)
    OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=p.id AND s.user_id=%s))''',(proposal_id,user_id,user_id)).fetchone()
   if not ok:return None
   return [dict(r) for r in c.execute('''SELECT id,filename,content_type,byte_size,created_at FROM uploaded_files
    WHERE proposal_id=%s ORDER BY created_at,id''',(proposal_id,)).fetchall()]
 def get(self,user_id,proposal_id,file_id):
  with self.connect() as c:
   row=c.execute('''SELECT f.filename,f.content_type,b.content FROM uploaded_files f JOIN uploaded_file_contents b ON b.file_id=f.id
    JOIN proposals p ON p.id=f.proposal_id WHERE p.id=%s AND f.id=%s AND
    (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=p.workspace_id AND m.user_id=%s)
    OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=p.id AND s.user_id=%s))''',(proposal_id,file_id,user_id,user_id)).fetchone()
   return dict(row) if row else None

def make_file_router(auth,store):
 router=APIRouter(prefix='/api')
 def current(request):
  raw=request.cookies.get(COOKIE)
  try:user=auth.repo.session_user(security.token_hash(raw),utcnow()) if raw else None
  except ValueError:user=None
  if not user:raise HTTPException(401,'Sign in required.')
  return user['id']
 @router.get('/proposals/{proposal_id}/files')
 def list_files(proposal_id:UUID,request:Request):
  files=store.list(current(request),str(proposal_id))
  if files is None:raise HTTPException(404,'Proposal not found or access denied.')
  return {'files':files}
 @router.get('/proposals/{proposal_id}/files/{file_id}')
 def get_file(proposal_id:UUID,file_id:UUID,request:Request):
  file=store.get(current(request),str(proposal_id),str(file_id))
  if not file:raise HTTPException(404,'File not found or access denied.')
  name=re.sub(r'[^A-Za-z0-9._-]+','_',file['filename']).strip('._')[:150] or 'document'
  return Response(bytes(file['content']),media_type='application/octet-stream',headers={
   'Content-Disposition':f'attachment; filename="{name}"','X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})
 return router
