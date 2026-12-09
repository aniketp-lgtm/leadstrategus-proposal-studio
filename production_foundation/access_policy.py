"""Authorization decisions; callers must obtain verified identity and roles from the database."""
ROLES={'owner':3,'editor':2,'viewer':1}

def effective_role(workspace_role, proposal_role):
 roles=[r for r in (workspace_role,proposal_role) if r in ROLES]
 return max(roles,key=ROLES.get) if roles else None

def can_view(workspace_role=None,proposal_role=None):
 return effective_role(workspace_role,proposal_role) is not None

def can_edit(workspace_role=None,proposal_role=None):
 return ROLES.get(effective_role(workspace_role,proposal_role),0)>=ROLES['editor']

def can_manage_workspace(workspace_role=None):
 return workspace_role=='owner'

def can_manage_proposal_shares(workspace_role=None):
 # The owner controls grants; a proposal-specific editor cannot grant broader access.
 return workspace_role=='owner'
