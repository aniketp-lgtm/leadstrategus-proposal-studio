"""PostgreSQL workspace and proposal-access operations.

Callers must authenticate every request. Grant mutations check owner status inside
SQL. Direct proposal grants do not provide access to workspace membership or
other proposals. Connections must return dictionary rows and commit on success.
"""
from uuid import uuid4
from datetime import datetime, timezone
import json

class WorkspaceStore:
    def __init__(self, connect, password_only=False):
        self.connect = connect
        self.password_only = password_only

    def create_workspace(self, user_id, name):
        wid = str(uuid4())
        with self.connect() as c:
            c.execute('INSERT INTO workspaces (id,name,owner_id) VALUES (%s,%s,%s)', (wid,name,user_id))
            c.execute("INSERT INTO workspace_members (workspace_id,user_id,role) VALUES (%s,%s,'owner')", (wid,user_id))
        return {'id':wid,'name':name,'role':'owner'}

    def list_workspaces(self, user_id):
        with self.connect() as c:
            return [dict(r) for r in c.execute('''SELECT w.id,w.name,m.role FROM workspaces w
                JOIN workspace_members m ON m.workspace_id=w.id
                WHERE m.user_id=%s ORDER BY w.created_at DESC''',(user_id,)).fetchall()]

    def list_members(self,user_id,workspace_id):
        with self.connect() as c:
            owner = c.execute("SELECT 1 FROM workspace_members WHERE workspace_id=%s AND user_id=%s AND role='owner'",(workspace_id,user_id)).fetchone()
            if not owner: return None
            return [dict(r) for r in c.execute('''SELECT u.id,u.email,m.role FROM workspace_members m
                JOIN app_users u ON u.id=m.user_id WHERE m.workspace_id=%s ORDER BY u.email''',(workspace_id,)).fetchall()]

    def set_member(self,user_id,workspace_id,email,role):
        # Verified mode restricts recipients to verified accounts; owner cannot be demoted.
        with self.connect() as c:
            row=c.execute('''INSERT INTO workspace_members(workspace_id,user_id,role)
                SELECT w.id,u.id,%s FROM workspaces w JOIN app_users u ON u.email=%s AND (u.email_verified=true OR %s)
                JOIN workspace_members owner ON owner.workspace_id=w.id AND owner.user_id=%s AND owner.role='owner'
                WHERE w.id=%s AND u.id<>w.owner_id
                ON CONFLICT(workspace_id,user_id) DO UPDATE SET role=EXCLUDED.role
                WHERE workspace_members.role<>'owner' RETURNING user_id''',(role,email,self.password_only,user_id,workspace_id)).fetchone()
            return bool(row)

    def remove_member(self,user_id,workspace_id,member_id):
        with self.connect() as c:
            row=c.execute('''DELETE FROM workspace_members m WHERE m.workspace_id=%s AND m.user_id=%s
                AND m.role<>'owner' AND EXISTS (SELECT 1 FROM workspace_members owner
                WHERE owner.workspace_id=m.workspace_id AND owner.user_id=%s AND owner.role='owner')
                RETURNING m.user_id''',(workspace_id,member_id,user_id)).fetchone()
            return bool(row)

    def list_proposals(self,user_id):
        with self.connect() as c:
            return [dict(r) for r in c.execute('''SELECT p.id,p.workspace_id,p.client,p.approved,p.version,p.updated_at,
                CASE WHEN m.role='owner' THEN 'owner' WHEN m.role='editor' OR s.role='editor' THEN 'editor' ELSE 'viewer' END AS role
                FROM proposals p LEFT JOIN workspace_members m ON m.workspace_id=p.workspace_id AND m.user_id=%s
                LEFT JOIN proposal_shares s ON s.proposal_id=p.id AND s.user_id=%s
                WHERE m.user_id IS NOT NULL OR s.user_id IS NOT NULL ORDER BY p.updated_at DESC''',(user_id,user_id)).fetchall()]

    def get_proposal(self,user_id,proposal_id):
        with self.connect() as c:
            row=c.execute('''SELECT p.*,CASE WHEN m.role='owner' THEN 'owner' WHEN m.role='editor' OR s.role='editor'
                THEN 'editor' ELSE 'viewer' END AS role FROM proposals p
                LEFT JOIN workspace_members m ON m.workspace_id=p.workspace_id AND m.user_id=%s
                LEFT JOIN proposal_shares s ON s.proposal_id=p.id AND s.user_id=%s
                WHERE p.id=%s AND (m.user_id IS NOT NULL OR s.user_id IS NOT NULL)''',(user_id,user_id,proposal_id)).fetchone()
            return dict(row) if row else None

    def delete_proposal(self,user_id,proposal_id):
        # Lock the proposal while checking access and removing dependent records.
        with self.connect() as c:
            row=c.execute('''SELECT p.id FROM proposals p JOIN workspace_members m ON m.workspace_id=p.workspace_id
                WHERE p.id=%s AND m.user_id=%s AND m.role='owner' FOR UPDATE''',(proposal_id,user_id)).fetchone()
            if not row:return 'not_found'
            active=c.execute("SELECT id FROM jobs WHERE proposal_id=%s AND status IN ('queued','running','awaiting_review') LIMIT 1",(proposal_id,)).fetchone()
            if active:return 'active'
            c.execute('DELETE FROM jobs WHERE proposal_id=%s',(proposal_id,))
            c.execute('DELETE FROM uploaded_files WHERE proposal_id=%s',(proposal_id,))
            c.execute('DELETE FROM proposals WHERE id=%s',(proposal_id,))
            return 'deleted'

    def list_shares(self,user_id,proposal_id):
        with self.connect() as c:
            owner=c.execute('''SELECT 1 FROM proposals p JOIN workspace_members m ON m.workspace_id=p.workspace_id
                WHERE p.id=%s AND m.user_id=%s AND m.role='owner' ''',(proposal_id,user_id)).fetchone()
            if not owner:return None
            return [dict(r) for r in c.execute('''SELECT u.id,u.email,s.role FROM proposal_shares s JOIN app_users u ON u.id=s.user_id
                WHERE s.proposal_id=%s ORDER BY u.email''',(proposal_id,)).fetchall()]

    def set_share(self,user_id,proposal_id,email,role):
        with self.connect() as c:
            row=c.execute('''INSERT INTO proposal_shares(proposal_id,user_id,role,granted_by)
                SELECT p.id,u.id,%s,%s FROM proposals p JOIN app_users u ON u.email=%s AND (u.email_verified=true OR %s)
                JOIN workspace_members m ON m.workspace_id=p.workspace_id AND m.user_id=%s AND m.role='owner'
                WHERE p.id=%s AND u.id<>%s
                ON CONFLICT(proposal_id,user_id) DO UPDATE SET role=EXCLUDED.role,granted_by=EXCLUDED.granted_by
                RETURNING user_id''',(role,user_id,email,self.password_only,user_id,proposal_id,user_id)).fetchone()
            return bool(row)

    def remove_share(self,user_id,proposal_id,recipient_id):
        with self.connect() as c:
            row=c.execute('''DELETE FROM proposal_shares s WHERE s.proposal_id=%s AND s.user_id=%s
                AND EXISTS (SELECT 1 FROM proposals p JOIN workspace_members m ON m.workspace_id=p.workspace_id
                WHERE p.id=s.proposal_id AND m.user_id=%s AND m.role='owner') RETURNING s.user_id''',
                (proposal_id,recipient_id,user_id)).fetchone()
            return bool(row)

    def create_draft(self,user_id,workspace_id,client,inputs):
        pid=str(uuid4());now=datetime.now(timezone.utc)
        with self.connect() as c:
            row=c.execute('''INSERT INTO proposals(id,workspace_id,creator_id,client,inputs,analysis,research,warnings,body,approved,version,created_at,updated_at)
                SELECT %s,w.id,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb,%s::jsonb,%s,false,1,%s,%s
                FROM workspaces w JOIN workspace_members m ON m.workspace_id=w.id AND m.user_id=%s
                WHERE w.id=%s AND m.role IN ('owner','editor') RETURNING id,version''',
                (pid,user_id,client,json.dumps(inputs),'{}','[]','[]','',now,now,user_id,workspace_id)).fetchone()
            return dict(row) if row else None

    def save_draft(self,user_id,proposal_id,expected_version,body):
        # A single conditional UPDATE checks membership and version at the time of writing.
        # The prior content is retained as a version in the same transaction.
        now=datetime.now(timezone.utc)
        with self.connect() as c:
            before=c.execute('''SELECT p.body,p.version FROM proposals p WHERE p.id=%s AND
                (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=p.workspace_id AND m.user_id=%s AND m.role IN ('owner','editor'))
                OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=p.id AND s.user_id=%s AND s.role='editor'))''',
                (proposal_id,user_id,user_id)).fetchone()
            if not before:return ('not_found',None)
            row=c.execute('''UPDATE proposals SET body=%s,approved=false,version=version+1,updated_at=%s
                WHERE id=%s AND version=%s AND
                (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=proposals.workspace_id AND m.user_id=%s AND m.role IN ('owner','editor'))
                OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=proposals.id AND s.user_id=%s AND s.role='editor')) RETURNING version''',
                (body,now,proposal_id,expected_version,user_id,user_id)).fetchone()
            if not row:return ('conflict',None)
            # expected_version ties the prior body to the version written. A second writer
            # cannot win the UPDATE if the row changed after our SELECT.
            c.execute('INSERT INTO proposal_versions(id,proposal_id,body,event,created_at) VALUES (%s,%s,%s,%s,%s)',
                (str(uuid4()),proposal_id,before['body'],'before_edit',now))
            return ('ok',dict(row))

    def list_versions(self,user_id,proposal_id):
        with self.connect() as c:
            allowed=c.execute('''SELECT p.id FROM proposals p WHERE p.id=%s AND
                (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=p.workspace_id AND m.user_id=%s)
                OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=p.id AND s.user_id=%s))''',
                (proposal_id,user_id,user_id)).fetchone()
            if not allowed:return None
            return [dict(r) for r in c.execute('''SELECT id,event,created_at,substr(body,1,180) AS excerpt FROM proposal_versions
                WHERE proposal_id=%s ORDER BY created_at DESC,id DESC LIMIT 100''',(proposal_id,)).fetchall()]

    def restore_version(self,user_id,proposal_id,version_id,expected_version):
        with self.connect() as c:
            version=c.execute('''SELECT v.body FROM proposal_versions v JOIN proposals p ON p.id=v.proposal_id
                WHERE p.id=%s AND v.id=%s AND
                (EXISTS (SELECT 1 FROM workspace_members m WHERE m.workspace_id=p.workspace_id AND m.user_id=%s AND m.role IN ('owner','editor'))
                OR EXISTS (SELECT 1 FROM proposal_shares s WHERE s.proposal_id=p.id AND s.user_id=%s AND s.role='editor'))''',
                (proposal_id,version_id,user_id,user_id)).fetchone()
        if not version:return ('not_found',None)
        # save_draft rechecks authorization and the expected version in its write transaction.
        return self.save_draft(user_id,proposal_id,expected_version,version['body'])
