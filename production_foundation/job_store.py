"""Durable PostgreSQL generation jobs; no paid call is replayed automatically."""
import json
from uuid import uuid4
from datetime import datetime,timedelta,timezone

def now():return datetime.now(timezone.utc)
def dumps(data):return json.dumps(data,ensure_ascii=False,default=str)
def obj(value):return json.loads(value) if isinstance(value,str) else value

class JobStore:
    def __init__(self,connect):self.connect=connect
    def create(self,user_id,workspace_id,client,payload,uploads=None):
        job=str(uuid4());proposal=str(uuid4());stamp=now()
        with self.connect() as c:
            row=c.execute('''INSERT INTO proposals(id,workspace_id,creator_id,client,inputs,analysis,research,warnings,body,approved,version,created_at,updated_at)
                SELECT %s,w.id,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb,%s::jsonb,%s,false,1,%s,%s
                FROM workspaces w JOIN workspace_members m ON m.workspace_id=w.id AND m.user_id=%s
                WHERE w.id=%s AND m.role IN ('owner','editor') RETURNING id''',
                (proposal,user_id,client,dumps(payload),'{}','[]','[]','',stamp,stamp,user_id,workspace_id)).fetchone()
            if not row:return None
            c.execute('''INSERT INTO jobs(id,workspace_id,created_by,status,message,proposal_id,error,created_at,updated_at)
                VALUES (%s,%s,%s,'queued',%s,%s,NULL,%s,%s)''',
                (job,workspace_id,user_id,'Waiting to start',proposal,stamp,stamp))
            c.execute("INSERT INTO job_tasks(job_id,kind,base_version,payload) VALUES (%s,'prepare',1,%s::jsonb)",(job,'{}'))
            for upload in uploads or []:
                fid=str(uuid4());raw=upload['content']
                c.execute('''INSERT INTO uploaded_files(id,workspace_id,proposal_id,filename,content_type,byte_size,object_key,created_by,created_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                    (fid,workspace_id,proposal,upload['name'],upload['content_type'],len(raw),'postgres:'+fid,user_id,stamp))
                c.execute('INSERT INTO uploaded_file_contents(file_id,content) VALUES (%s,%s)',(fid,raw))
        return {'job_id':job,'proposal_id':proposal}
    def create_revision(self,user_id,proposal_id,expected_version,kind,payload):
        if kind not in ('revision','section_revision','category_change'):raise ValueError('Invalid revision type.')
        job=str(uuid4());stamp=now()
        with self.connect() as c:
            row=c.execute('''INSERT INTO jobs(id,workspace_id,created_by,status,message,proposal_id,error,created_at,updated_at)
                SELECT %s,p.workspace_id,%s,'queued',%s,p.id,NULL,%s,%s FROM proposals p WHERE p.id=%s AND p.version=%s
                AND (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=p.workspace_id AND m.user_id=%s AND m.role IN ('owner','editor'))
                OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=p.id AND s.user_id=%s AND s.role='editor')) RETURNING proposal_id''',
                (job,user_id,'Waiting to start',stamp,stamp,proposal_id,expected_version,user_id,user_id)).fetchone()
            if not row:return None
            c.execute('INSERT INTO job_tasks(job_id,kind,base_version,payload) VALUES (%s,%s,%s,%s::jsonb)',
                (job,kind,expected_version,dumps(payload)))
        return {'job_id':job,'proposal_id':proposal_id}
    def claim(self,job_id):
        with self.connect() as c:
            job=c.execute('''UPDATE jobs SET status='running',message=%s,updated_at=%s
                WHERE id=%s AND status='queued' RETURNING proposal_id,created_by''',('Preparing proposal',now(),job_id)).fetchone()
            if not job:return None
            row=c.execute('''SELECT p.client,p.inputs,p.version,p.body,p.analysis,p.research,p.warnings FROM proposals p WHERE p.id=%s AND
                (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=p.workspace_id AND m.user_id=%s AND m.role IN ('owner','editor'))
                OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=p.id AND s.user_id=%s AND s.role='editor'))''',
                (job['proposal_id'],job['created_by'],job['created_by'])).fetchone()
            if not row:
                c.execute("UPDATE jobs SET status='failed',message='Generation stopped',error=%s,updated_at=%s WHERE id=%s",('Proposal access is no longer available.',now(),job_id))
                return None
            task=c.execute('SELECT kind,base_version,payload FROM job_tasks WHERE job_id=%s',(job_id,)).fetchone()
            if task and task['base_version']!=row['version']:
                c.execute("UPDATE jobs SET status='failed',message='Generation stopped',error=%s,updated_at=%s WHERE id=%s",('Draft changed before revision started. Reload before retrying.',now(),job_id))
                return None
            return {'proposal_id':str(job['proposal_id']),'user_id':str(job['created_by']),
                    'client':row['client'],'inputs':obj(row['inputs']),'version':row['version'],
                    'body':row['body'],'analysis':obj(row['analysis']) or {},'research':obj(row['research']) or [],
                    'warnings':obj(row['warnings']) or [],'kind':task['kind'] if task else 'generation',
                    'task':obj(task['payload']) if task else {}}
    def save_preview(self,job_id,job_data,analysis,refs,research,warnings):
        stamp=now();inputs=dict(job_data['inputs']);inputs['reference_snapshot']=refs
        inputs['visual_reference']=inputs['reference_selection'].get('visual_reference')
        with self.connect() as c:
            job=c.execute("SELECT id FROM jobs WHERE id=%s AND status='running' FOR UPDATE",(job_id,)).fetchone()
            if not job:return False
            changed=c.execute('''UPDATE proposals SET inputs=%s::jsonb,analysis=%s::jsonb,research=%s::jsonb,warnings=%s::jsonb,version=version+1,updated_at=%s
                WHERE id=%s AND version=%s AND (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=proposals.workspace_id
                AND m.user_id=%s AND m.role IN ('owner','editor')) OR EXISTS (SELECT 1 FROM proposal_shares s
                WHERE s.proposal_id=proposals.id AND s.user_id=%s AND s.role='editor')) RETURNING version''',
                (dumps(inputs),dumps(analysis),dumps(research),dumps(warnings),stamp,job_data['proposal_id'],job_data['version'],job_data['user_id'],job_data['user_id'])).fetchone()
            if not changed:
                c.execute("UPDATE jobs SET status='failed',error=%s,message='Review stopped',updated_at=%s WHERE id=%s",
                    ('Draft changed or access was removed while analysis was running.',stamp,job_id));return False
            c.execute("UPDATE job_tasks SET base_version=%s WHERE job_id=%s",(changed['version'],job_id))
            c.execute("UPDATE jobs SET status='awaiting_review',message='Review the analysis and selected references',updated_at=%s WHERE id=%s",(stamp,job_id))
            return True
    def review(self,user_id,job_id):
        with self.connect() as c:
            row=c.execute('''SELECT p.analysis,p.inputs,p.research,p.warnings,j.proposal_id FROM jobs j JOIN proposals p ON p.id=j.proposal_id
                WHERE j.id=%s AND j.status='awaiting_review' AND (EXISTS (SELECT 1 FROM workspace_members m
                WHERE m.workspace_id=p.workspace_id AND m.user_id=%s) OR EXISTS (SELECT 1 FROM proposal_shares s
                WHERE s.proposal_id=p.id AND s.user_id=%s))''',(job_id,user_id,user_id)).fetchone()
            if not row:return None
            analysis=obj(row['analysis']) or {};inputs=obj(row['inputs']) or {}
            return {'proposal_id':row['proposal_id'],'analysis':{k:analysis.get(k) for k in ('client_objective','target_market','desired_services','category_id','category_reason','uncertainties_and_conflicts',
                'agreed_points','discussed_not_agreed','open_decisions','stated_currency')},
                'references':[{'id':str(r['id']),'name':r['name'],'category':r['category'],'reason':r.get('reason','')} for r in inputs.get('reference_snapshot',[])],
                'research':obj(row['research']) or [],'warnings':obj(row['warnings']) or []}
    def resume(self,user_id,job_id,confirmed=None):
        with self.connect() as c:
            row=c.execute('''SELECT j.id,j.proposal_id,p.version,t.base_version FROM jobs j JOIN proposals p ON p.id=j.proposal_id
                JOIN job_tasks t ON t.job_id=j.id WHERE j.id=%s AND j.status='awaiting_review' AND t.kind='prepare'
                AND (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=p.workspace_id AND m.user_id=%s AND m.role IN ('owner','editor'))
                OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=p.id AND s.user_id=%s AND s.role='editor')) FOR UPDATE''',
                (job_id,user_id,user_id)).fetchone()
            if not row or row['version']!=row['base_version']:return False
            # The consultant's answers travel with the analysis; the version is unchanged so the draft task still matches.
            if confirmed:c.execute("UPDATE proposals SET analysis=analysis||%s::jsonb WHERE id=%s",(dumps({'consultant_confirmed':confirmed}),row['proposal_id']))
            c.execute("UPDATE job_tasks SET kind='draft' WHERE job_id=%s",(job_id,))
            c.execute("UPDATE jobs SET status='queued',message='Waiting to draft',created_by=%s,updated_at=%s WHERE id=%s",(user_id,now(),job_id))
            return True
    def cancel_review(self,user_id,job_id):
        with self.connect() as c:
            row=c.execute('''UPDATE jobs SET status='cancelled',message='Drafting cancelled; analysis and input were saved',updated_at=%s
                WHERE id=%s AND status='awaiting_review' AND EXISTS (SELECT 1 FROM proposals p WHERE p.id=jobs.proposal_id AND
                (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=p.workspace_id AND m.user_id=%s AND m.role IN ('owner','editor'))
                OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=p.id AND s.user_id=%s AND s.role='editor'))) RETURNING id''',
                (now(),job_id,user_id,user_id)).fetchone()
            return bool(row)
    def progress(self,job_id,message):
        with self.connect() as c:
            row=c.execute("UPDATE jobs SET message=%s,updated_at=%s WHERE id=%s AND status='running' RETURNING id",(message[:200],now(),job_id)).fetchone()
            if not row:raise RuntimeError('Generation job is no longer active.')
    def heartbeat(self,job_id):
        with self.connect() as c:
            return bool(c.execute("UPDATE jobs SET updated_at=%s WHERE id=%s AND status='running' RETURNING id",(now(),job_id)).fetchone())
    def finish(self,job_id,job_data,result):
        stamp=now();inputs=dict(job_data['inputs'])
        if job_data['kind'] in ('generation','draft'):
            inputs['reference_snapshot']=result['references_used']
            inputs['visual_reference']=inputs['reference_selection'].get('visual_reference')
        if 'reference_snapshot' in result:inputs['reference_snapshot']=result['reference_snapshot']
        with self.connect() as c:
            locked=c.execute("SELECT id FROM jobs WHERE id=%s AND status='running' FOR UPDATE",(job_id,)).fetchone()
            if not locked:return False
            row=c.execute('''UPDATE proposals SET inputs=%s::jsonb,analysis=%s::jsonb,research=%s::jsonb,warnings=%s::jsonb,
                body=%s,approved=false,version=version+1,updated_at=%s WHERE id=%s AND version=%s AND
                (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=proposals.workspace_id AND m.user_id=%s AND m.role IN ('owner','editor'))
                OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=proposals.id AND s.user_id=%s AND s.role='editor')) RETURNING id''',
                (dumps(inputs),dumps(result['analysis']),dumps(result['research']),dumps(result['warnings']),result['body'],stamp,
                 job_data['proposal_id'],job_data['version'],job_data['user_id'],job_data['user_id'])).fetchone()
            if not row:
                c.execute("UPDATE jobs SET status='failed',message='Generation stopped',error=%s,updated_at=%s WHERE id=%s",
                    ('Draft changed or workspace access was removed while generation was running. Existing edits were preserved.',stamp,job_id))
                return False
            if job_data['kind'] not in ('generation','draft'):
                c.execute('INSERT INTO proposal_versions(id,proposal_id,body,event,created_at) VALUES (%s,%s,%s,%s,%s)',
                    (str(uuid4()),job_data['proposal_id'],job_data['body'],'before_revision',stamp))
            c.execute("UPDATE jobs SET status='completed',message='Proposal ready for review',error=NULL,updated_at=%s WHERE id=%s",(stamp,job_id))
            return True
    def fail(self,job_id,message):
        with self.connect() as c:
            c.execute("UPDATE jobs SET status='failed',message='Generation stopped',error=%s,updated_at=%s WHERE id=%s AND status IN ('queued','running')",(message[:500],now(),job_id))
    def list_for_proposal(self,user_id,proposal_id):
        with self.connect() as c:
            allowed=c.execute('''SELECT p.id FROM proposals p WHERE p.id=%s AND
                (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=p.workspace_id AND m.user_id=%s)
                OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=p.id AND s.user_id=%s))''',
                (proposal_id,user_id,user_id)).fetchone()
            if not allowed:return None
            return [dict(r) for r in c.execute('''SELECT id,status,message,created_at,updated_at FROM jobs
                WHERE proposal_id=%s ORDER BY created_at DESC,id DESC LIMIT 30''',(proposal_id,)).fetchall()]
    def get(self,user_id,job_id,stale_minutes=30):
        with self.connect() as c:
            row=c.execute('''SELECT j.id,j.status,j.message,j.proposal_id,j.error,j.created_at,j.updated_at FROM jobs j WHERE j.id=%s AND
                (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=j.workspace_id AND m.user_id=%s)
                OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=j.proposal_id AND s.user_id=%s))''',(job_id,user_id,user_id)).fetchone()
            if not row:return None
            # A job that stopped reporting for longer than provider timeouts is not replayed.
            if row['status'] in ('queued','running'):
                updated=c.execute('''UPDATE jobs SET status='failed',message='Generation interrupted',error=%s,updated_at=%s
                    WHERE id=%s AND status IN ('queued','running') AND updated_at<%s
                    RETURNING id,status,message,proposal_id,error,created_at,updated_at''',
                    ('The service stopped responding; your draft and inputs remain saved. Start a new job if needed.',now(),job_id,now()-timedelta(minutes=stale_minutes))).fetchone()
                if updated:row=updated
            return dict(row)
