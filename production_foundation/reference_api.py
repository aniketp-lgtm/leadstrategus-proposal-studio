"""Reference-library and approval endpoints for the isolated staging app."""
from uuid import UUID
import base64,re
from pathlib import Path
from fastapi.responses import Response
from fastapi import APIRouter,HTTPException,Request
from pydantic import BaseModel,Field
from auth_api import COOKIE
from auth_service import utcnow
import security
from reference_documents import extract_reference
from reference_store import choose_references

class FileInput(BaseModel):
    name:str=Field(min_length=1,max_length=200)
    data:str=Field(min_length=1,max_length=11184812)
class ReferenceInput(BaseModel):
    file:FileInput
    title:str=Field(default='',max_length=200)
    category:str
    industry:str=Field(default='',max_length=300)
    geography:str=Field(default='',max_length=300)
    services:str=Field(default='',max_length=300)
class SelectionInput(BaseModel):
    mode:str='automatic'
    ids:list[UUID]=Field(default_factory=list,max_items=10)
    visual_id:UUID|None=None
    analysis:dict=Field(default_factory=dict)
class ApprovalInput(BaseModel):version:int=Field(ge=1)

def make_reference_router(auth_service,store):
    router=APIRouter(prefix='/api')
    def current(request):
        raw=request.cookies.get(COOKIE)
        try:user=auth_service.repo.session_user(security.token_hash(raw),utcnow()) if raw else None
        except ValueError:user=None
        if not user:raise HTTPException(401,'Sign in required.')
        return user['id']
    def mutation(request):
        if request.headers.get('origin')!=auth_service.config.app_url.rstrip('/'):
            raise HTTPException(403,'Invalid request origin.')
        return current(request)
    @router.get('/reference-proposals')
    def references(request:Request):current(request);return {'references':store.list_all()}
    @router.post('/reference-proposals',status_code=201)
    def add_reference(data:ReferenceInput,request:Request):
        mutation(request)
        try:
            doc=extract_reference(data.file.name,data.file.data)
            mime={'.pdf':'application/pdf','.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                  '.txt':'text/plain','.md':'text/markdown'}
            attachment={'name':doc['name'],'content_type':mime.get(Path(doc['name']).suffix.lower(),'application/octet-stream'),
                        'content':base64.b64decode(data.file.data,validate=True)}
            return store.add(data.title.strip() or doc['name'],data.category,doc['text'],doc['visual_profile'],
                {key:getattr(data,key).strip() for key in ('industry','geography','services')},attachment)
        except ValueError as e:raise HTTPException(400,str(e))
    @router.get('/reference-proposals/{reference_id}/file')
    def original_file(reference_id:UUID,request:Request):
        current(request);file=store.original_file(str(reference_id))
        if not file:raise HTTPException(404,'Original file not available. Re-upload the reference to add it.')
        name=re.sub(r'[^A-Za-z0-9._-]+','_',file['filename']).strip('._')[:150] or 'reference'
        return Response(bytes(file['content']),media_type='application/octet-stream',headers={
            'Content-Disposition':f'attachment; filename="{name}"','X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})
    @router.delete('/reference-proposals/{reference_id}')
    def delete_reference(reference_id:UUID,request:Request):
        mutation(request)
        if not store.remove(str(reference_id)):raise HTTPException(404,'Reference not found.')
        return {'ok':True}
    @router.post('/reference-proposals/select')
    def select(data:SelectionInput,request:Request):
        mutation(request)
        try:
            selected=store.snapshot(data.mode,[str(i) for i in data.ids],str(data.visual_id) if data.visual_id else None)
            candidates=store.candidates(data.analysis.get('category_id')) if data.mode=='automatic' else []
            refs=choose_references(data.analysis,selected,candidates)
            # Do not send reference bodies to the browser merely to show the selection.
            return {'references':[{'id':r['id'],'name':r['name'],'category':r['category'],'reason':r['reason']} for r in refs],
                    'visual_reference':selected.get('visual_reference',{}).get('id')}
        except ValueError as e:raise HTTPException(400,str(e))
    @router.post('/proposals/{proposal_id}/approve')
    def approve(proposal_id:UUID,data:ApprovalInput,request:Request):
        user=mutation(request)
        try:status,result=store.approve_and_learn(user,str(proposal_id),data.version)
        except ValueError as e:raise HTTPException(400,str(e))
        if status=='not_found':raise HTTPException(404,'Proposal not found or access denied.')
        if status=='conflict':raise HTTPException(409,'Proposal changed. Reload before approving.')
        return result
    return router
