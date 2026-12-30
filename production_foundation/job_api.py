"""Authenticated generation and job polling routes for the staging app."""
from uuid import UUID
import base64
from pathlib import Path
from fastapi import APIRouter,HTTPException,Request
from pydantic import BaseModel,Field
from auth_api import COOKIE
from auth_service import utcnow
from reference_documents import extract_reference
from reference_store import CATEGORIES
import security

class Upload(BaseModel):
    name:str=Field(min_length=1,max_length=200)
    data:str=Field(min_length=1,max_length=11184812)
class RevisionRequest(BaseModel):
    version:int=Field(ge=1)
    instructions:str=Field(default='',max_length=20000)
    section:str=Field(default='',max_length=500000)
    category:str=''
class Decision(BaseModel):
    question:str=Field(default='',max_length=500)
    answer:str=Field(default='',max_length=1000)
class Confirmation(BaseModel):
    # What the consultant confirms in the analysis review before drafting starts.
    currency:str=Field(default='',max_length=12)
    pricing:dict[str,str]=Field(default_factory=dict)
    agreed:list[str]=Field(default_factory=list,max_length=30)
    decisions:list[Decision]=Field(default_factory=list,max_length=30)
    notes:str=Field(default='',max_length=4000)
    def cleaned(self):
        out={}
        if self.currency.strip():out['currency']=self.currency.strip()
        pricing={k:v.strip()[:1000] for k,v in self.pricing.items() if k in ('abm','event','advisory','intelligence') and v.strip()}
        if pricing:out['pricing']=pricing
        agreed=[x.strip()[:500] for x in self.agreed if x.strip()]
        if agreed:out['agreed_after_review']=agreed
        decisions=[{'question':d.question.strip(),'answer':d.answer.strip()} for d in self.decisions if d.question.strip() and d.answer.strip()]
        if decisions:out['decisions']=decisions
        if self.notes.strip():out['notes']=self.notes.strip()
        return out
class GenerateRequest(BaseModel):
    client:str=Field(min_length=1,max_length=200)
    notes:str=Field(default='',max_length=2000000)
    files:list[Upload]=Field(default_factory=list,max_items=10)
    category:str='auto'
    research:bool=True
    reference_mode:str='automatic'
    reference_ids:list[UUID]=Field(default_factory=list,max_items=10)
    visual_reference_id:UUID|None=None

def make_job_router(auth_service,store,runner,references,workspace_store):
    router=APIRouter(prefix='/api')
    def current(request):
        raw=request.cookies.get(COOKIE)
        try:user=auth_service.repo.session_user(security.token_hash(raw),utcnow()) if raw else None
        except ValueError:user=None
        if not user:raise HTTPException(401,'Sign in required.')
        return user['id']
    @router.post('/workspaces/{workspace_id}/generate',status_code=202)
    def generate(workspace_id:UUID,data:GenerateRequest,request:Request):
        if request.headers.get('origin')!=auth_service.config.app_url.rstrip('/'):raise HTTPException(403,'Invalid request origin.')
        user=current(request);client=data.client.strip()
        if not client:raise HTTPException(400,'Client name is required.')
        if data.category!='auto' and data.category not in CATEGORIES:raise HTTPException(400,'Choose a valid category.')
        if sum(len(f.data) for f in data.files)>32*1024*1024:raise HTTPException(413,'Combined uploaded file data is too large.')
        try:
            selection=references.snapshot(data.reference_mode,[str(x) for x in data.reference_ids],str(data.visual_reference_id) if data.visual_reference_id else None)
            docs=[extract_reference(f.name,f.data,limit_chars=2000000) for f in data.files]
            chunks=[data.notes.strip()] if data.notes.strip() else []
            chunks += ['--- DOCUMENT: '+d['name']+' ---\n'+d['text'] for d in docs]
            material='\n\n'.join(chunks)
            if not material.strip():raise ValueError('Provide client notes or documents.')
            if len(material)>2000000:raise ValueError('Combined client material exceeds 2,000,000 characters; no material was truncated.')
            mime={'.pdf':'application/pdf','.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                  '.txt':'text/plain','.md':'text/markdown'}
            uploads=[{'name':d['name'],'content_type':mime.get(Path(d['name']).suffix.lower(),'application/octet-stream'),
                      'content':base64.b64decode(f.data,validate=True)} for d,f in zip(docs,data.files)]
            payload={'materials':material,'filenames':[d['name'] for d in docs],'research_enabled':data.research,
                     'category_request':data.category,'reference_selection':selection}
            result=runner.submit(user,str(workspace_id),client,payload,uploads)
        except ValueError as e:raise HTTPException(400,str(e))
        except RuntimeError:raise HTTPException(503,'The generator could not start. Try again shortly.')
        if result is None:raise HTTPException(404,'Workspace not found or access denied.')
        return result
    @router.post('/proposals/{proposal_id}/revision-jobs/{kind}',status_code=202)
    def revise(proposal_id:UUID,kind:str,data:RevisionRequest,request:Request):
        if request.headers.get('origin')!=auth_service.config.app_url.rstrip('/'):raise HTTPException(403,'Invalid request origin.')
        user=current(request)
        proposal=workspace_store.get_proposal(user,str(proposal_id))
        if not proposal or proposal.get('role') not in ('owner','editor'):raise HTTPException(404,'Proposal not found or access denied.')
        if proposal['version']!=data.version:raise HTTPException(409,'Proposal changed. Reload before revising.')
        if kind not in ('revision','section_revision','category_change'):raise HTTPException(400,'Unsupported revision type.')
        if kind in ('revision','section_revision') and not data.instructions.strip():raise HTTPException(400,'Describe the changes you want.')
        if kind=='section_revision' and not data.section.strip():raise HTTPException(400,'Select the section to revise.')
        if kind=='category_change' and data.category not in CATEGORIES:raise HTTPException(400,'Choose a valid category.')
        try:result=runner.submit_revision(user,str(proposal_id),data.version,kind,
            {'instructions':data.instructions,'section':data.section,'category':data.category})
        except RuntimeError:raise HTTPException(503,'The generator could not start. Try again shortly.')
        if not result:raise HTTPException(409,'Proposal changed or access was removed. Reload before revising.')
        return result
    @router.get('/proposals/{proposal_id}/jobs')
    def proposal_jobs(proposal_id:UUID,request:Request):
        result=store.list_for_proposal(current(request),str(proposal_id))
        if result is None:raise HTTPException(404,'Proposal not found or access denied.')
        return {'jobs':result}
    @router.get('/jobs/{job_id}/review')
    def review(job_id:UUID,request:Request):
        result=store.review(current(request),str(job_id))
        if not result:raise HTTPException(404,'Review not found or access denied.')
        return result
    @router.post('/jobs/{job_id}/continue',status_code=202)
    def continue_job(job_id:UUID,request:Request,data:Confirmation|None=None):
        if request.headers.get('origin')!=auth_service.config.app_url.rstrip('/'):raise HTTPException(403,'Invalid request origin.')
        user=current(request)
        try:started=runner.resume(user,str(job_id),data.cleaned() if data else None)
        except RuntimeError:raise HTTPException(503,'The generator could not start. Try again shortly.')
        if not started:raise HTTPException(409,'Review is no longer available, the proposal changed, or access was removed.')
        return {'ok':True}
    @router.post('/jobs/{job_id}/cancel')
    def cancel_job(job_id:UUID,request:Request):
        if request.headers.get('origin')!=auth_service.config.app_url.rstrip('/'):raise HTTPException(403,'Invalid request origin.')
        if not store.cancel_review(current(request),str(job_id)):raise HTTPException(409,'Review is no longer available or access was removed.')
        return {'ok':True}
    @router.get('/jobs/{job_id}')
    def job(job_id:UUID,request:Request):
        result=store.get(current(request),str(job_id))
        if not result:raise HTTPException(404,'Job not found or access denied.')
        return result
    return router
