"""Extract a safe, approximate visual profile and apply it to Word exports.
Only presentation attributes are retained; reference text and images are not copied.
"""
from io import BytesIO
from pathlib import Path
from copy import deepcopy
import re
from collections import Counter
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from pypdf import PdfReader
import layouts

DEFAULT={'width':8.268,'height':11.693,'left':.75,'right':.75,'top':.7,'bottom':.7,'font':'Arial','body_size':10.5,'heading_font':'Arial','heading_size':14,'heading_color':'203962','table_header':'E7EDF2','title_align':'left','header_align':'center'}

def _bounded(value,default,low,high):
 try:return max(low,min(high,float(value)))
 except (TypeError,ValueError):return default

def _font_name(value,default='Arial'):
 value=re.sub(r'^[A-Z]{6}\+', '', str(value or '')).lstrip('/')
 value=re.sub(r'[^A-Za-z0-9 ._-]', '', value).strip()[:80]
 return value or default

def _color(value,default):
 value=str(value or '').replace('#','').upper()
 return value if re.fullmatch(r'[0-9A-F]{6}',value) else default

def _first_rgb(font):
 try:return str(font.color.rgb) if font.color and font.color.rgb else None
 except Exception:return None

def _color_fill(cell):
 shd=cell._tc.tcPr.find(qn('w:shd')) if cell._tc.tcPr is not None else None
 return _color(shd.get(qn('w:fill')),'E7EDF2') if shd is not None else None

def _para_format(p,profile):
 for r in p.runs:
  if r.text.strip():
   if r.font.name:profile['heading_font']=_font_name(r.font.name)
   if r.font.size:profile['heading_size']=_bounded(r.font.size.pt,14,8,36)
   if _first_rgb(r.font):profile['heading_color']=_color(_first_rgb(r.font),'203962')
   break
 profile['title_align']={WD_ALIGN_PARAGRAPH.LEFT:'left',WD_ALIGN_PARAGRAPH.CENTER:'center',WD_ALIGN_PARAGRAPH.RIGHT:'right'}.get(p.alignment,'left')

def extract_profile(filename,raw):
 suffix=Path(filename).suffix.lower();profile=DEFAULT.copy()
 if suffix=='.docx':
  d=Document(BytesIO(raw));section=d.sections[0];profile['source_type']='docx'
  for key,attr in [('width','page_width'),('height','page_height'),('left','left_margin'),('right','right_margin'),('top','top_margin'),('bottom','bottom_margin')]:
   value=getattr(section,attr,None)
   if value:profile[key]=_bounded(value.inches,profile[key],.1 if key not in ('width','height') else 4,3 if key not in ('width','height') else 20)
  normal=d.styles['Normal'].font
  if normal.name:profile['font']=_font_name(normal.name)
  if normal.size:profile['body_size']=_bounded(normal.size.pt,10.5,8,18)
  try:
   heading=d.styles['Heading 1'].font
   if heading.name:profile['heading_font']=_font_name(heading.name)
   if heading.size:profile['heading_size']=_bounded(heading.size.pt,14,8,36)
   profile['heading_color']=_color(_first_rgb(heading),profile['heading_color'])
  except KeyError:pass
  paragraphs=[p for p in d.paragraphs if p.text.strip()]
  titles=[p for p in paragraphs if p.style and (p.style.name.lower().startswith('heading') or p.style.name.lower()=='title')]
  if titles:_para_format(titles[0],profile)
  if d.tables and d.tables[0].rows:
   fill=_color_fill(d.tables[0].rows[0].cells[0]);profile['table_header']=fill or profile['table_header']
  for p in section.header.paragraphs:
   if any(r._element.xpath('.//w:drawing') for r in p.runs):
    profile['header_align']={WD_ALIGN_PARAGRAPH.CENTER:'center',WD_ALIGN_PARAGRAPH.RIGHT:'right',WD_ALIGN_PARAGRAPH.LEFT:'left'}.get(p.alignment,'center');break
  # Preserve simple page border attributes, never previous client text or images.
  borders=section._sectPr.find(qn('w:pgBorders'))
  if borders is not None:
   sides={}
   for side in ('top','left','bottom','right'):
    x=borders.find(qn('w:'+side))
    if x is not None:
     val=x.get(qn('w:val'),'single');size=x.get(qn('w:sz'),'8');color=x.get(qn('w:color'),'000000')
     if val in ('single','double','dotted','dashed') and str(size).isdigit():sides[side]={'val':val,'size':int(_bounded(size,8,2,96)),'color':_color(color,'000000')}
   if sides:profile['page_borders']=sides
 elif suffix=='.pdf':
  r=PdfReader(BytesIO(raw));page=r.pages[0];profile['source_type']='pdf'
  profile['width']=_bounded(float(page.mediabox.width)/72,DEFAULT['width'],4,20);profile['height']=_bounded(float(page.mediabox.height)/72,DEFAULT['height'],4,20)
  samples=[]
  def visit(text,cm,tm,font,size):
   if text and text.strip() and isinstance(size,(float,int)) and 5<=size<=60:
    try:name=font.get('/BaseFont','') if font else ''
    except Exception:name=''
    samples.append((len(text.strip()),float(size),_font_name(name),float(tm[4])))
  try:page.extract_text(visitor_text=visit)
  except Exception:samples=[]
  if samples:
   sizes=Counter();fonts=Counter()
   for n,size,font,x in samples:sizes[round(size,1)]+=n;fonts[font]+=n
   profile['body_size']=_bounded(sizes.most_common(1)[0][0],10.5,8,18);profile['font']=fonts.most_common(1)[0][0]
   heading=[s for _,s,_,_ in samples if s>=profile['body_size']*1.15]
   if heading:profile['heading_size']=_bounded(max(heading),14,10,30)
   positive=[x/72 for _,_,_,x in samples if 0<x/72<2.5]
   if positive:profile['left']=profile['right']=_bounded(min(positive),.75,.35,1.5)
 else:return None
 return profile

def _alignment(value):return {'left':WD_ALIGN_PARAGRAPH.LEFT,'center':WD_ALIGN_PARAGRAPH.CENTER,'right':WD_ALIGN_PARAGRAPH.RIGHT}.get(value,WD_ALIGN_PARAGRAPH.LEFT)

def _apply_runs(p,text,default_font,default_size=None,default_bold=False,color=None):
 for part,url in layouts.link_parts(text):
  runs=[]
  for chunk,bold,italic,underline,font,size in layouts.inline_segments(part):
   run=p.add_run(chunk);run.font.name=_font_name(font or default_font);run.bold=bool(bold or default_bold);run.italic=bool(italic);run.underline=bool(underline)
   use=size or default_size
   if use:run.font.size=Pt(_bounded(use,10.5,6,50))
   if color:run.font.color.rgb=RGBColor.from_string(_color(color,'203962'))
   runs.append(run)
  if url and runs:layouts.hyperlink(p,runs,url)

def _borders(section,profile):
 sides=profile.get('page_borders') or {}
 if not sides:return
 borders=OxmlElement('w:pgBorders');borders.set(qn('w:offsetFrom'),'page')
 for side,style in sides.items():
  if side not in ('top','bottom','left','right'):continue
  node=OxmlElement('w:'+side);node.set(qn('w:val'),style['val']);node.set(qn('w:sz'),str(style['size']));node.set(qn('w:color'),style['color']);borders.append(node)
 section._sectPr.append(borders)

def export_docx(body,category,client,profile):
 doc=Document();section=doc.sections[0]
 for key,attr in [('width','page_width'),('height','page_height'),('left','left_margin'),('right','right_margin'),('top','top_margin'),('bottom','bottom_margin')]:
  setattr(section,attr,Inches(_bounded(profile.get(key),DEFAULT[key],.1 if key not in ('width','height') else 4,3 if key not in ('width','height') else 20)))
 # Keep a usable text area even for unusual or malformed source margins.
 if section.left_margin.inches + section.right_margin.inches >= section.page_width.inches - 1:
  section.left_margin=section.right_margin=Inches(.5)
 if section.top_margin.inches + section.bottom_margin.inches >= section.page_height.inches - 1:
  section.top_margin=section.bottom_margin=Inches(.5)
 _borders(section,profile)
 normal=doc.styles['Normal'];normal.font.name=_font_name(profile.get('font'));normal.font.size=Pt(_bounded(profile.get('body_size'),10.5,8,18));normal.paragraph_format.space_after=Pt(6)
 header=section.header.paragraphs[0];header.alignment=_alignment(profile.get('header_align'))
 if layouts.LOGO.is_file():header.add_run().add_picture(str(layouts.LOGO),width=Inches(1.2))
 footer=section.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
 _apply_runs(footer,'LeadStrategus  |  '+client+'  |  ',profile.get('font','Arial'),8);layouts.page_num(footer)
 parts=layouts.parse_blocks(body)
 if parts and parts[0][0]=='heading':
  part=parts.pop(0);p=doc.add_paragraph();p.alignment=_alignment(profile.get('title_align'))
  _apply_runs(p,part[2],profile.get('heading_font','Arial'),profile.get('heading_size',14),True,profile.get('heading_color'));p.paragraph_format.space_after=Pt(12)
 for part in parts:
  kind=part[0]
  if kind=='heading':
   p=doc.add_paragraph(style='Heading '+str(min(part[1],3)));_apply_runs(p,part[2],profile.get('heading_font','Arial'),profile.get('heading_size',14) if part[1]==1 else max(10,float(profile.get('heading_size',14))-2),True,profile.get('heading_color'))
  elif kind in ('paragraph','bullet','numbered'):
   p=doc.add_paragraph(style='List Bullet' if kind=='bullet' else None);text=(part[1]+' '+part[2]) if kind=='numbered' else part[1];_apply_runs(p,text,profile.get('font','Arial'))
  elif kind=='table':
   table=doc.add_table(rows=0,cols=len(part[1][0]));table.style='Table Grid'
   for index,row in enumerate(part[1]):
    cells=table.add_row().cells
    for i,text in enumerate(row):
     p=cells[i].paragraphs[0];_apply_runs(p,text,profile.get('font','Arial'),9,index==0)
     if index==0:layouts.shade(cells[i],_color(profile.get('table_header'),'E7EDF2'))
   doc.add_paragraph()
 out=BytesIO();doc.save(out);return out.getvalue()
