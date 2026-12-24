"""Shared-reference operations for the staging PostgreSQL backend.

All callers must authenticate a verified company user. References are global to
LeadStrategus, including client-facing approved proposals. Original uploads are available to verified company users.
"""
import hashlib
import json
import re
from datetime import datetime, timezone
from uuid import uuid4

CATEGORIES={'abm','event','combined','advisory','intelligence'}
MAX_REFERENCE_CHARS=200_000
STOP={'their','with','from','into','for','and','the','that','this','these','those','which','company','companies','client','proposal','lead','leads','service','services','business','market','target','generation','based','leadstrategus','support','across','program','programme','using','including'}

def strip_internal_review(body):
    lines=body.splitlines(keepends=True)
    for i,line in enumerate(lines):
        match=re.match(r'^\s*#{1,6}\s+(.+)',line)
        if match:
            heading=re.sub(r'\[\[(?:/?(?:B|I|U|FONT)|FONT=[^\]]+)\]\]|[*_`]', '',match.group(1)).strip()
            if re.match(r'^INTERNAL REVIEW\b',heading,re.I):
                return ''.join(lines[:i]).strip()
    return body.strip()

def _text(value):
    if isinstance(value,list):return ' '.join(str(x) for x in value)
    return str(value or '')
def _words(value):return {x for x in re.findall(r'[a-z0-9]+',_text(value).lower()) if len(x)>2 and x not in STOP}
def _object(value):
    return json.loads(value) if isinstance(value,str) else value

def choose_references(plan,selection,candidates):
    """Return a deterministic snapshot and explain automatic selections.

    In specific mode no automatic candidates are read or appended. This selection
    Frozen selections preserve exactly the examples reviewed before drafting.
    """
    mode=selection.get('mode','automatic')
    if mode=='automatic' and 'frozen_references' in selection:
        refs=selection['frozen_references']
        # An empty snapshot is valid: the category had no saved reference when the analysis was reviewed.
        if refs is None or any(not x.get('body') for x in refs):raise ValueError('The reviewed reference snapshot is unavailable.')
        return refs
    if mode in ('single','specific'):
        refs=selection.get('references') or []
        if not refs or (mode=='single' and len(refs)!=1) or any(not r.get('body') for r in refs):
            raise ValueError('Select the required reference proposals again.')
        return [{**r,'reason':'Selected by you.'} for r in refs]
    if mode!='automatic':raise ValueError('Unsupported reference selection mode.')
    category=plan.get('category_id')
    if category not in CATEGORIES:raise ValueError('Select a valid proposal category.')
    terms=set()
    for field in ('client_objective','offerings','target_market','desired_services','relevant_deliverable_ideas'):
        terms |= _words(plan.get(field,''))
    ranked=[]
    for source in candidates:
        if source.get('category')!=category:continue
        item=dict(source)
        overlap=terms & _words(' '.join(_text(item.get(k,'')) for k in ('body','industry','geography','services')))
        item['reason'] = ('Same category; matched client terms: '+', '.join(sorted(overlap)[:8])+'.') if overlap else 'Same category; no specific client terms matched.'
        ranked.append((len(overlap),item))
    # Database already supplies newest first. Python's stable sort preserves ties.
    ranked.sort(key=lambda x:x[0],reverse=True)
    # No saved reference in this category: draft without an example instead of failing the job.
    if not ranked:return []
    return [item for _,item in ranked[:2]]

class ReferenceStore:
    def __init__(self,connect):self.connect=connect
    def list_all(self):
        with self.connect() as c:
            return [dict(r) for r in c.execute('''SELECT id,name,category,created_at,industry,geography,services,
                length(body) AS characters,(visual_profile IS NOT NULL) AS visual_available,source_proposal_id,
                EXISTS(SELECT 1 FROM reference_file_contents f WHERE f.reference_id=reference_proposals.id) AS original_available
                FROM reference_proposals ORDER BY created_at DESC,id''').fetchall()]
    def get(self,ident):
        with self.connect() as c:
            row=c.execute('SELECT id,name,category,body,created_at,visual_profile FROM reference_proposals WHERE id=%s',(ident,)).fetchone()
            if not row:return None
            result=dict(row);result['visual_profile']=_object(result['visual_profile'])
            return result
    def add(self,name,category,body,visual_profile=None,metadata=None,attachment=None):
        if not name or not name.strip() or len(name)>200:raise ValueError('Give the reference a name up to 200 characters.')
        if category not in CATEGORIES:raise ValueError('Choose a valid category.')
        if not body or not body.strip() or len(body)>MAX_REFERENCE_CHARS:raise ValueError('Reference text is empty or exceeds 200,000 characters.')
        metadata=metadata or {};digest=hashlib.sha256(body.encode('utf-8')).hexdigest();ident=str(uuid4());now=datetime.now(timezone.utc)
        with self.connect() as c:
            # A global transaction lock serialises duplicate checks across workers.
            # hashtext derives the same lock for equal content and category.
            c.execute('SELECT pg_advisory_xact_lock(hashtext(%s),hashtext(%s))',(digest,category))
            existing=c.execute('SELECT id,visual_profile FROM reference_proposals WHERE sha256=%s AND category=%s',(digest,category)).fetchone()
            encoded=json.dumps(visual_profile) if visual_profile else None
            if existing:
                upgraded=False
                if encoded and not existing['visual_profile']:
                    c.execute('UPDATE reference_proposals SET visual_profile=%s::jsonb WHERE id=%s',(encoded,existing['id']))
                    upgraded=True
                if attachment:
                    inserted=c.execute('''INSERT INTO reference_file_contents(reference_id,filename,content_type,content)
                        VALUES (%s,%s,%s,%s) ON CONFLICT(reference_id) DO NOTHING RETURNING reference_id''',
                        (existing['id'],attachment['name'],attachment['content_type'],attachment['content'])).fetchone()
                    upgraded=bool(inserted) or upgraded
                if upgraded:return {'id':existing['id'],'upgraded':True}
                raise ValueError('This proposal is already saved in that category.')
            c.execute('''INSERT INTO reference_proposals(id,name,category,body,sha256,created_at,visual_profile,industry,geography,services)
                VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s)''',
                (ident,name.strip(),category,body,digest,now,encoded,metadata.get('industry',''),metadata.get('geography',''),metadata.get('services','')))
            if attachment:
                c.execute('INSERT INTO reference_file_contents(reference_id,filename,content_type,content) VALUES (%s,%s,%s,%s)',
                    (ident,attachment['name'],attachment['content_type'],attachment['content']))
        return {'id':ident,'upgraded':False}
    def original_file(self,ident):
        with self.connect() as c:
            row=c.execute('SELECT filename,content_type,content FROM reference_file_contents WHERE reference_id=%s',(ident,)).fetchone()
            return dict(row) if row else None
    def remove(self,ident):
        with self.connect() as c:
            return bool(c.execute('DELETE FROM reference_proposals WHERE id=%s RETURNING id',(ident,)).fetchone())
    def snapshot(self,mode,ids,visual_id=None):
        if mode=='automatic':
            if ids or visual_id:raise ValueError('Automatic mode does not accept selected references.')
            return {'mode':'automatic'}
        if mode not in ('single','specific') or not ids or len(ids)>10:raise ValueError('Select one to ten reference proposals.')
        unique=list(dict.fromkeys(str(x) for x in ids))
        if mode=='single' and len(unique)!=1:raise ValueError('Single mode requires exactly one reference.')
        refs=[]
        for ident in unique:
            ref=self.get(ident)
            if not ref:raise ValueError('A selected reference is no longer available.')
            refs.append(ref)
        result={'mode':mode,'references':refs}
        if visual_id:
            match=next((r for r in refs if str(r['id'])==str(visual_id)),None)
            if not match:raise ValueError('Choose a visual layout from the selected references.')
            if not match['visual_profile']:raise ValueError('The selected reference has no saved layout profile. Re-upload its source file.')
            result['visual_reference']={'id':str(match['id']),'name':match['name'],'profile':match['visual_profile']}
        return result
    def candidates(self,category):
        with self.connect() as c:
            return [dict(r) for r in c.execute('''SELECT id,name,category,body,industry,geography,services
                FROM reference_proposals WHERE category=%s ORDER BY created_at DESC,id''',(category,)).fetchall()]
    def approve_and_learn(self,user_id,proposal_id,expected_version):
        now=datetime.now(timezone.utc)
        with self.connect() as c:
            # Lock the proposal, then recheck editor access and version before approval.
            row=c.execute('''SELECT p.body,p.analysis,p.client,p.version FROM proposals p WHERE p.id=%s
                AND (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=p.workspace_id AND m.user_id=%s AND m.role IN ('owner','editor'))
                OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=p.id AND s.user_id=%s AND s.role='editor')) FOR UPDATE''',
                (proposal_id,user_id,user_id)).fetchone()
            if not row:return ('not_found',None)
            if row['version']!=expected_version:return ('conflict',None)
            reusable=strip_internal_review(row['body'] or '')
            if not reusable or len(reusable)>MAX_REFERENCE_CHARS:raise ValueError('Proposal text is empty or exceeds the reference-library limit.')
            analysis=_object(row['analysis']) or {};category=analysis.get('category_id')
            if category not in CATEGORIES:raise ValueError('Choose a valid proposal category before approval.')
            digest=hashlib.sha256(reusable.encode('utf-8')).hexdigest();name=('Approved proposal — '+row['client'])[:200]
            # The approval and global library snapshot are committed as one transaction.
            updated=c.execute('''UPDATE proposals SET approved=true,version=version+1,updated_at=%s WHERE id=%s AND version=%s
                AND (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=proposals.workspace_id AND m.user_id=%s AND m.role IN ('owner','editor'))
                OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=proposals.id AND s.user_id=%s AND s.role='editor')) RETURNING version''',
                (now,proposal_id,expected_version,user_id,user_id)).fetchone()
            if not updated:return ('conflict',None)
            c.execute('''INSERT INTO reference_proposals(id,name,category,body,sha256,created_at,source_proposal_id)
                VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(source_proposal_id) DO UPDATE SET
                name=EXCLUDED.name,category=EXCLUDED.category,body=EXCLUDED.body,sha256=EXCLUDED.sha256,
                created_at=EXCLUDED.created_at,visual_profile=NULL''',
                (str(uuid4()),name,category,reusable,digest,now,proposal_id))
            c.execute('INSERT INTO proposal_versions(id,proposal_id,body,event,created_at) VALUES (%s,%s,%s,%s,%s)',
                (str(uuid4()),proposal_id,row['body'],'approved',now))
            return ('ok',{'version':updated['version'],'reference_visibility':'all verified LeadStrategus users'})
