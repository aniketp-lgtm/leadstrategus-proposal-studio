"""Proposal types and the example-derived structures available to the generator."""
CATEGORIES = {
 'abm': {
  'label':'Account-based lead generation',
  'description':'Ongoing account identification, buying-signal research, outreach and meetings.',
  'examples':['04_20261119 Trussed_AI_US_ABM_Proposal.txt','06_Cprime_Elabor8_ANZ_LinkedIn_ABM_Proposal_v2.txt'],
  'structure':'Executive summary; account identification and buying signals; personas; ABM approach and delivery; content if relevant; execution assumptions; investment and terms; why LeadStrategus.',
  'visual':'Cprime and Trussed ABM style: LeadStrategus logo, dark-blue title band, blue and teal section headings, structured tables and footer.',
 },
 'event': {
  'label':'Event or tradeshow lead generation',
  'description':'Event selection, pre-event outreach, meeting preparation and follow-up.',
  'examples':['05_20261119 Trussed_AI_Tradeshow_Proposal_Final.txt'],
  'structure':'Executive summary; event-led approach; pre-event and post-event deliverables; suitable event shortlist with sources where available; execution assumptions; per-event investment and terms; why LeadStrategus.',
  'visual':'Trussed event style: LeadStrategus logo, pale-blue title band, plum headings, compact content, deliverables and event tables.',
 },
 'combined': {
  'label':'Combined ABM and event lead generation',
  'description':'A recurring ABM campaign plus one or more separately scoped event campaigns.',
  'examples':['02_Hyperlink_InfoSystem_UAE_ABM_Event_Proposal_2.txt','03_Hyperlink_InfoSystem_US_ABM_Event_Proposal_3.txt'],
  'structure':'Executive summary; account and persona logic; ABM approach, delivery, content and assumptions; separate event-led delivery, shortlisted events and assumptions; investment for each service; terms and why LeadStrategus.',
  'visual':'Hyperlink style: LeadStrategus logo, medium-blue title band, blue headings, contrasting subtitle, explanatory tables and footer.',
 },
 'advisory': {
  'label':'Account intelligence and ongoing advisory',
  'description':'Account research, stakeholder mapping, outreach and deal-level guidance over an ongoing engagement.',
  'examples':['01_LeadStrategus_Speridian_BFSI_Proposal_Revised.txt'],
  'structure':'Engagement objective; engagement at a glance; detailed scope and deliverables; how the programme works; success measures; client responsibilities; investment; terms; why LeadStrategus; acceptance if appropriate.',
  'visual':'Speridian style: minimalist LeadStrategus client header, centered navy title, numbered navy headings, engagement summary table and confidentiality footer.',
 },
 'intelligence': {
  'label':'One-time account intelligence and data delivery',
  'description':'A defined account-data project delivered in phases or milestones, potentially with packages.',
  'examples':['07_Databery_Proposal_Ennobel.txt'],
  'structure':'Executive summary; account-data and research depth; research method; scope by service; optional packages; delivery milestones and payment schedule; terms and next step.',
  'visual':'Ennobel proposal structure adapted to LeadStrategus branding: compact title, strong numbered headings, deliverable and package tables, milestone schedule and footer.',
 },
}
DEFAULT_CATEGORY='abm'

def get(key):
 return CATEGORIES.get(key,CATEGORIES[DEFAULT_CATEGORY])

def instructions(key):
 c=get(key)
 return f"Selected category: {c['label']}.\nCategory-specific structure (adapt to actual scope): {c['structure']}\nPresentation reference: {c['visual']}"
