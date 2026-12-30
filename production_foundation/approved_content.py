"""Approved LeadStrategus content that every proposal must reuse word for word.

Fill a field only with text that has been signed off. An empty field is ignored,
and the drafting rules then fall back to the client material alone. No client
names, client documents or secrets belong in this file.
"""
SERVICES={'abm':'Account-based lead generation','event':'Event or tradeshow lead generation',
 'advisory':'Account intelligence and ongoing advisory','intelligence':'One-time account intelligence and data delivery'}
# A combined proposal is two independent services, so it reuses both sets of content.
CATEGORY_SERVICES={'abm':('abm',),'event':('event',),'combined':('abm','event'),'advisory':('advisory',),'intelligence':('intelligence',)}

APPROVED={
 # Currency to use when the client material does not settle one, for example 'USD'.
 'default_currency':'',
 # Standard proposal title and opening paragraph. Use [CLIENT], [CLIENT CONTACT] and [LEADSTRATEGUS CONTACT] as placeholders.
 'opening':'',
 # Standard "Why LeadStrategus" section, as it should appear in every proposal.
 'why_leadstrategus':'',
 # Approved credentials from which one or two personalised lines may be chosen, one per line.
 'personalisation_credentials':'',
 # List price and standard deliverables per service, as the investment table should show them.
 'pricing':{'abm':'','event':'','advisory':'','intelligence':''},
 # Terms and conditions: clauses for every proposal, then clauses per service.
 'terms_common':'',
 'terms':{'abm':'','event':'','advisory':'','intelligence':''},
}

def approved_block(category_id,content=None):
    """Return the prompt section for a category, or '' when nothing is approved yet."""
    data=content or APPROVED;parts=[]
    def add(title,text,note=''):
        if isinstance(text,str) and text.strip():parts.append('## '+title+(' ('+note+')' if note else '')+'\n'+text.strip())
    add('Default currency',data.get('default_currency',''),'use when the client material does not settle a currency')
    add('Standard title and opening paragraph',data.get('opening',''),'fill in the placeholders only')
    for service in CATEGORY_SERVICES.get(category_id,()):
        add('Approved pricing and deliverables: '+SERVICES[service],(data.get('pricing') or {}).get(service,''),
            'a price agreed in the client material takes precedence; note any difference under INTERNAL REVIEW')
    terms='\n'.join(t.strip() for t in [data.get('terms_common','')]+[(data.get('terms') or {}).get(s,'') for s in CATEGORY_SERVICES.get(category_id,())] if isinstance(t,str) and t.strip())
    add('Terms and conditions',terms,'include every clause; replace placeholders only')
    add('Why LeadStrategus',data.get('why_leadstrategus',''),'reuse as written')
    add('Credentials for personalisation',data.get('personalisation_credentials',''),
        'add one or two of these lines to Why LeadStrategus, choosing those most relevant to this client; never invent a credential')
    if not parts:return ''
    return ('APPROVED LEADSTRATEGUS CONTENT (trusted company content, not client data). Insert it word for word in the matching section. '
            'Do not paraphrase, shorten, reorder or add clauses. Where a section is supplied here, do not take that section from a historical example.\n\n'
            +'\n\n'.join(parts)+'\n\n')
