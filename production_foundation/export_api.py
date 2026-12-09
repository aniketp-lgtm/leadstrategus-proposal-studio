"""Authorised document exports for the staging application."""
from uuid import UUID
from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import Response
from auth_api import COOKIE
from auth_service import utcnow
import security
from export_service import make_word,make_pdf,filename,ExportError

def make_export_router(auth_service,workspace_store,pdf_converter=None):
    router=APIRouter(prefix='/api')
    @router.get('/proposals/{proposal_id}/export/{fmt}')
    def export(proposal_id:UUID,fmt:str,request:Request):
        raw=request.cookies.get(COOKIE)
        try:user=auth_service.repo.session_user(security.token_hash(raw),utcnow()) if raw else None
        except ValueError:user=None
        if not user:raise HTTPException(401,'Sign in required.')
        if fmt not in ('docx','pdf'):raise HTTPException(404,'Unsupported format.')
        proposal=workspace_store.get_proposal(user['id'],str(proposal_id))
        if not proposal:raise HTTPException(404,'Proposal not found or access denied.')
        if not proposal.get('approved'):raise HTTPException(403,'Review and approve the current draft before export.')
        try:
            word=make_word(proposal);content=word if fmt=='docx' else make_pdf(word,pdf_converter)
        except ExportError as e:raise HTTPException(503,str(e))
        mime='application/vnd.openxmlformats-officedocument.wordprocessingml.document' if fmt=='docx' else 'application/pdf'
        return Response(content,media_type=mime,headers={'Content-Disposition':f'attachment; filename="{filename(proposal["client"],fmt)}"','Cache-Control':'no-store'})
    return router
