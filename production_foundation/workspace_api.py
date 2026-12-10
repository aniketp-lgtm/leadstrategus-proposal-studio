"""Authenticated API for workspace membership and individual proposal grants.

Not a replacement for the legacy proposal API: the remaining endpoints must
also be rewritten with authorization before exposure on a public website.
"""
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from auth_api import COOKIE
from auth_service import utcnow
import security

class WorkspaceInput(BaseModel):
    name: str = Field(min_length=1,max_length=120)
class DraftInput(BaseModel):
    client: str = Field(min_length=1,max_length=200)
    inputs: dict = Field(default_factory=dict)
class DraftSave(BaseModel):
    body: str = Field(max_length=2000000)
    version: int = Field(ge=1)
class RestoreVersion(BaseModel):
    version_id: UUID
    version: int = Field(ge=1)
class GrantInput(BaseModel):
    email: str = Field(min_length=1,max_length=254)
    role: str

def make_workspace_router(auth_service, store):
    router=APIRouter(prefix='/api')
    def current(request):
        raw=request.cookies.get(COOKIE)
        try: user=auth_service.repo.session_user(security.token_hash(raw),utcnow()) if raw else None
        except ValueError: user=None
        if not user: raise HTTPException(401,'Sign in required.')
        return user['id']
    def mutation(request):
        if request.headers.get('origin') != auth_service.config.app_url.rstrip('/'):
            raise HTTPException(403,'Invalid request origin.')
        return current(request)
    def grant(data):
        try: email=security.normalize_company_email(data.email)
        except ValueError: raise HTTPException(400,'Enter a valid company email.')
        if data.role not in ('viewer','editor'): raise HTTPException(400,'Role must be viewer or editor.')
        return email,data.role
    def denied(): raise HTTPException(404,'Item or verified user not found, or access denied.')
    @router.get('/workspaces')
    def workspaces(request:Request): return {'workspaces':store.list_workspaces(current(request))}
    @router.post('/workspaces',status_code=201)
    def create(data:WorkspaceInput,request:Request):
        user=mutation(request); name=data.name.strip()
        if not name:raise HTTPException(400,'Workspace name cannot be empty.')
        return store.create_workspace(user,name)
    @router.get('/workspaces/{workspace_id}/members')
    def members(workspace_id:UUID,request:Request):
        result=store.list_members(current(request),str(workspace_id))
        if result is None:denied()
        return {'members':result}
    @router.put('/workspaces/{workspace_id}/members')
    def add_member(workspace_id:UUID,data:GrantInput,request:Request):
        user=mutation(request);email,role=grant(data)
        if not store.set_member(user,str(workspace_id),email,role):denied()
        return {'ok':True}
    @router.delete('/workspaces/{workspace_id}/members/{member_id}')
    def remove_member(workspace_id:UUID,member_id:UUID,request:Request):
        if not store.remove_member(mutation(request),str(workspace_id),str(member_id)):denied()
        return {'ok':True}
    @router.post('/workspaces/{workspace_id}/proposals',status_code=201)
    def create_draft(workspace_id:UUID,data:DraftInput,request:Request):
        user=mutation(request);client=data.client.strip()
        if not client:raise HTTPException(400,'Client name cannot be empty.')
        result=store.create_draft(user,str(workspace_id),client,data.inputs)
        if result is None:denied()
        return result
    @router.put('/proposals/{proposal_id}/draft')
    def save_draft(proposal_id:UUID,data:DraftSave,request:Request):
        status,result=store.save_draft(mutation(request),str(proposal_id),data.version,data.body)
        if status=='not_found':denied()
        if status=='conflict':raise HTTPException(409,'This proposal changed. Reload it before saving your edits.')
        return result
    @router.get('/proposals')
    def proposals(request:Request):return {'proposals':store.list_proposals(current(request))}
    @router.get('/proposals/{proposal_id}')
    def proposal(proposal_id:UUID,request:Request):
        result=store.get_proposal(current(request),str(proposal_id))
        if result is None:denied()
        return result
    @router.delete('/proposals/{proposal_id}')
    def delete_proposal(proposal_id:UUID,request:Request):
        result=store.delete_proposal(mutation(request),str(proposal_id))
        if result=='not_found':denied()
        if result=='active':raise HTTPException(409,'Finish or cancel the proposal’s active job before deleting it.')
        return {'ok':True}
    @router.get('/proposals/{proposal_id}/versions')
    def versions(proposal_id:UUID,request:Request):
        rows=store.list_versions(current(request),str(proposal_id))
        if rows is None:denied()
        return {'versions':rows}
    @router.post('/proposals/{proposal_id}/restore-version')
    def restore(proposal_id:UUID,data:RestoreVersion,request:Request):
        status,result=store.restore_version(mutation(request),str(proposal_id),str(data.version_id),data.version)
        if status=='not_found':denied()
        if status=='conflict':raise HTTPException(409,'This proposal changed. Reload it before restoring a version.')
        return result
    @router.get('/proposals/{proposal_id}/shares')
    def shares(proposal_id:UUID,request:Request):
        result=store.list_shares(current(request),str(proposal_id))
        if result is None:denied()
        return {'shares':result}
    @router.put('/proposals/{proposal_id}/shares')
    def add_share(proposal_id:UUID,data:GrantInput,request:Request):
        user=mutation(request);email,role=grant(data)
        if not store.set_share(user,str(proposal_id),email,role):denied()
        return {'ok':True}
    @router.delete('/proposals/{proposal_id}/shares/{recipient_id}')
    def remove_share(proposal_id:UUID,recipient_id:UUID,request:Request):
        if not store.remove_share(mutation(request),str(proposal_id),str(recipient_id)):denied()
        return {'ok':True}
    return router
