"""Category-specific, editable Word and matching PDF layout builders."""
from pathlib import Path
from io import BytesIO
import re
from xml.sax.saxutils import escape
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from categories import get as category

ROOT=Path(__file__).resolve().parent
LOGO=ROOT/'assets'/'leadstrategus-logo.jpg'
PROFILES={
 'abm':{'banner':'203962','heading':'203962','sub':'008080','footer':'667783','left':.764,'right':.764,'page':'a4','logo':'center','name':'ABM proposal'},
 'event':{'banner':'8FAFDB','heading':'681D42','sub':'681D42','footer':'667078','left':.5,'right':.5,'page':'letter','logo':'right','name':'Event lead generation proposal'},
 'combined':{'banner':'5B9BD5','heading':'1F4E79','sub':'9C193F','footer':'667078','left':.5,'right':.5,'page':'a4','logo':'right','name':'ABM and event proposal'},
 'advisory':{'banner':None,'heading':'173452','sub':'173452','footer':'303B43','left':.85,'right':.85,'page':'letter','logo':'text','name':'Account intelligence and advisory proposal'},
 'intelligence':{'banner':None,'heading':'23225A','sub':'4C238B','footer':'667078','left':.75,'right':.75,'page':'letter','logo':'left','name':'Account intelligence proposal'},
}

# The browser stores supported rich text in explicit, allowlisted inline tags.
# Tokenise rather than executing HTML; unknown tags remain ordinary text.
INLINE_TOKEN=re.compile(r'(\[\[(?:/?(?:B|I|U|FONT|SIZE)|FONT=(?:Arial|Times New Roman|Courier New)|SIZE=(?:8|10|12|14|18|24|36))\]\]|\*\*|__|(?<!\*)\*(?!\*)|(?:(?<!\w)_(?=\S)|(?<=\S)_(?!\w)))',re.I)

def inline_segments(text):
 text=re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)',r'\1 (\2)',text)
 state={'b':False,'i':False,'u':False,'font':None,'size':None}; stacks={'b':[],'i':[],'u':[],'font':[],'size':[]}
 md={'bold':False,'italic':False}; pos=0
 for match in INLINE_TOKEN.finditer(text):
  chunk=text[pos:match.start()].replace('`','')
  if chunk:yield chunk, state['b'] or md['bold'], state['i'] or md['italic'], state['u'], state['font'], state['size']
  token=match.group(); upper=token.upper()
  if token in ('**','__'):md['bold']=not md['bold']
  elif token in ('*','_'):md['italic']=not md['italic']
  else:
   inside=token[2:-2]; close=inside.startswith('/'); key=inside.lstrip('/').split('=',1)[0].lower()
   if close:
    if stacks[key]:state[key]=stacks[key].pop()
   else:
    stacks[key].append(state[key]);state[key]=inside.split('=',1)[1] if key in ('font','size') and '=' in inside else True
  pos=match.end()
 chunk=text[pos:].replace('`','')
 if chunk:yield chunk, state['b'] or md['bold'], state['i'] or md['italic'], state['u'], state['font'], state['size']

# Markdown links and bare web addresses become clickable links in exports.
LINK=re.compile(r'\[([^\]\n]+)\]\((https?://[^\s)]+)\)|(https?://[^\s<>\]\[)]+)')
def link_parts(text):
 """Yield (text, url) pieces; url is None for ordinary text."""
 pos=0
 for m in LINK.finditer(text):
  label,url=(m.group(1),m.group(2)) if m.group(2) else (m.group(3),m.group(3))
  end=m.end()
  if not m.group(2):
   trimmed=url.rstrip('.,;:!?\'"*_');end-=len(url)-len(trimmed);label=url=trimmed
  if m.start()>pos:yield text[pos:m.start()],None
  yield label,url
  pos=end
 if pos<len(text):yield text[pos:],None

def hyperlink(paragraph,runs,url):
 """Wrap runs already added to the paragraph in a clickable external link."""
 rid=paragraph.part.relate_to(url,'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink',is_external=True)
 link=OxmlElement('w:hyperlink');link.set(qn('r:id'),rid);link.set(qn('w:history'),'1')
 for run in runs:
  run.font.color.rgb=RGBColor.from_string('0563C1');run.underline=True;link.append(run._r)
 paragraph._p.append(link)

def inline_plain(text):
 return ''.join(x[0] for x in inline_segments(text)).strip()

def strip_internal_review(text):
 # Detect heading text after removing supported inline formatting.
 lines=text.splitlines(keepends=True)
 for i,line in enumerate(lines):
  match=re.match(r'^\s*#{1,6}\s+(.+)',line)
  if match and re.match(r'^INTERNAL REVIEW\b',inline_plain(match.group(1)),re.I):
   return ''.join(lines[:i]).strip()
 return text.strip()

def parse_blocks(text):
 lines=text.splitlines(); out=[]; i=0
 while i<len(lines):
  line=lines[i].strip();i+=1
  if not line: continue
  if line.startswith('|') and i<len(lines) and re.match(r'^\s*\|?\s*:?-{3,}',lines[i]):
   rows=[[x.strip().replace(r'\|','|') for x in re.split(r'(?<!\\)\|',line.strip('|'))]];i+=1
   while i<len(lines) and lines[i].strip().startswith('|'):
    rows.append([x.strip().replace(r'\|','|') for x in re.split(r'(?<!\\)\|',lines[i].strip().strip('|'))]);i+=1
   width=max(len(r) for r in rows);out.append(('table',[r+['']*(width-len(r)) for r in rows]));continue
  heading=re.match(r'^(#{1,4})\s+(.+)',line)
  if heading: out.append(('heading',len(heading.group(1)),heading.group(2)));continue
  b=re.match(r'^[-*]\s+(.*)',line)
  if b:out.append(('bullet',b.group(1)));continue
  b=re.match(r'^(\d+[.)])\s+(.*)',line)
  if b:out.append(('numbered',b.group(1),b.group(2)));continue
  if line in ('---','***'):continue
  out.append(('paragraph',line))
 return out

def add_runs(paragraph, text, size=None, color=None, bold=False):
 for part,url in link_parts(text):
  runs=[]
  for chunk,is_bold,is_italic,is_underline,font,chosen_size in inline_segments(part):
   run=paragraph.add_run(chunk);run.bold=is_bold or bold;run.italic=is_italic;run.underline=is_underline
   if chosen_size:run.font.size=Pt(float(chosen_size))
   elif size:run.font.size=Pt(size)
   if color:run.font.color.rgb=RGBColor.from_string(color)
   run.font.name=font or 'Arial';runs.append(run)
  if url and runs:hyperlink(paragraph,runs,url)

def shade(cell, color):
 tcPr=cell._tc.get_or_add_tcPr();shd=tcPr.find(qn('w:shd'))
 if shd is None:shd=OxmlElement('w:shd');tcPr.append(shd)
 shd.set(qn('w:fill'),color)

def page_num(paragraph):
 field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');paragraph._p.append(field)

def export_docx(body,key,client):
 profile=PROFILES.get(key,PROFILES['abm']);doc=Document();sec=doc.sections[0]
 if profile['page']=='a4':sec.page_width=Inches(8.268);sec.page_height=Inches(11.693)
 else:sec.page_width=Inches(8.5);sec.page_height=Inches(11)
 sec.left_margin=Inches(profile['left']);sec.right_margin=Inches(profile['right']);sec.top_margin=Inches(.70);sec.bottom_margin=Inches(.68)
 normal=doc.styles['Normal'];normal.font.name='Arial';normal.font.size=Pt(10.5);normal.paragraph_format.space_after=Pt(6)
 for name,size in [('Heading 1',14),('Heading 2',12),('Heading 3',11)]:
  st=doc.styles[name];st.font.name='Arial';st.font.size=Pt(size);st.font.bold=True;st.font.color.rgb=RGBColor.from_string(profile['heading']);st.paragraph_format.keep_with_next=True
 header=sec.header.paragraphs[0]
 if profile['logo']=='text':
  header.alignment=WD_ALIGN_PARAGRAPH.LEFT;header.add_run().add_picture(str(LOGO),width=Inches(1.2));add_runs(header,'  |  '+client.upper(),8,'1D2C36',True)
 else:
  header.alignment={'center':WD_ALIGN_PARAGRAPH.CENTER,'right':WD_ALIGN_PARAGRAPH.RIGHT,'left':WD_ALIGN_PARAGRAPH.LEFT}[profile['logo']]
  header.add_run().add_picture(str(LOGO),width=Inches(1.2))
 footer=sec.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
 add_runs(footer,'LeadStrategus  |  '+client+'  |  ',8,profile['footer']);page_num(footer)
 parts=parse_blocks(body);title=category(key)['label']+' proposal'
 if parts and parts[0][0]=='heading':title=parts.pop(0)[2]
 if profile['banner']:
  table=doc.add_table(rows=1,cols=1);table.autofit=False;cell=table.cell(0,0);shade(cell,profile['banner']);p=cell.paragraphs[0]
  p.alignment=WD_ALIGN_PARAGRAPH.CENTER if key=='abm' else WD_ALIGN_PARAGRAPH.LEFT
  add_runs(p,title,15,'FFFFFF',True);p.paragraph_format.space_before=Pt(8);p.paragraph_format.space_after=Pt(8)
  doc.add_paragraph().paragraph_format.space_after=Pt(1)
 else:
  p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER if key=='advisory' else WD_ALIGN_PARAGRAPH.LEFT
  add_runs(p,title,19,profile['heading'],True);p.paragraph_format.space_after=Pt(12)
  p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER if key=='advisory' else WD_ALIGN_PARAGRAPH.LEFT
  add_runs(p,'Prepared for: '+client+'  |  Prepared by: LeadStrategus Pvt. Ltd.',9,'536774');p.paragraph_format.space_after=Pt(12)
 for b in parts:
  if b[0]=='heading':
   level=min(b[1],3);p=doc.add_paragraph(style='Heading '+str(level));add_runs(p,b[2],None,profile['sub'] if level>=3 else profile['heading'],True)
  elif b[0]=='paragraph':p=doc.add_paragraph();add_runs(p,b[1])
  elif b[0]=='bullet':p=doc.add_paragraph(style='List Bullet');add_runs(p,b[1])
  elif b[0]=='numbered':p=doc.add_paragraph();add_runs(p,b[1]+' '+b[2])
  elif b[0]=='table':
   table=doc.add_table(rows=0,cols=len(b[1][0]));table.style='Table Grid'
   for j,row in enumerate(b[1]):
    cells=table.add_row().cells
    for i,txt in enumerate(row):
     p=cells[i].paragraphs[0];add_runs(p,txt,9,bold=(j==0));p.paragraph_format.space_after=Pt(2)
     if j==0:shade(cells[i],'E7EDF2')
     elif j%2==0 and key in ('advisory','intelligence'):shade(cells[i],'F4F7F9')
   doc.add_paragraph().paragraph_format.space_after=Pt(1)
 out=BytesIO();doc.save(out);return out.getvalue()

PDF_FONTS={'Arial':'Helvetica','Times New Roman':'Times-Roman','Courier New':'Courier'}

def register_pdf_fonts():
 # Prefer installed Windows fonts; use available Unicode-capable substitutes on Linux.
 specs={
  'Arial':('LSArial',['arial.ttf','arialbd.ttf','ariali.ttf','arialbi.ttf'],['DejaVuSans.ttf','DejaVuSans-Bold.ttf','DejaVuSans-Oblique.ttf','DejaVuSans-BoldOblique.ttf']),
  'Times New Roman':('LSTimes',['times.ttf','timesbd.ttf','timesi.ttf','timesbi.ttf'],['DejaVuSerif.ttf','DejaVuSerif-Bold.ttf','DejaVuSerif-Italic.ttf','DejaVuSerif-BoldItalic.ttf']),
  'Courier New':('LSCourier',['cour.ttf','courbd.ttf','couri.ttf','courbi.ttf'],['DejaVuSansMono.ttf','DejaVuSansMono-Bold.ttf','DejaVuSansMono-Oblique.ttf','DejaVuSansMono-BoldOblique.ttf'])
 }
 for family,(name,windows,linux) in specs.items():
  choices=[([Path('C:/Windows/Fonts') / f for f in windows]),([Path('/usr/share/fonts/truetype/dejavu') / f for f in linux])]
  files=next((choice for choice in choices if all(x.exists() for x in choice)),None)
  if not files:continue
  names=[name,name+'Bold',name+'Italic',name+'BoldItalic']
  try:
   for n,path in zip(names,files):pdfmetrics.registerFont(TTFont(n,str(path)))
   pdfmetrics.registerFontFamily(name,normal=names[0],bold=names[1],italic=names[2],boldItalic=names[3]);PDF_FONTS[family]=name
  except Exception:pass
 return PDF_FONTS

def rich(text):
 pieces=[]
 for part,url in link_parts(text):
  inner=[]
  for chunk,bold,italic,underline,font,chosen_size in inline_segments(part):
   chunk=escape(chunk)
   if bold:chunk='<b>'+chunk+'</b>'
   if italic:chunk='<i>'+chunk+'</i>'
   if underline:chunk='<u>'+chunk+'</u>'
   if font or chosen_size:
    attrs=(' name="'+PDF_FONTS.get(font,'Helvetica')+'"' if font else '')+(' size="'+str(chosen_size)+'"' if chosen_size else '')
    chunk='<font'+attrs+'>'+chunk+'</font>'
   inner.append(chunk)
  joined=''.join(inner)
  pieces.append('<a href="'+escape(url,{'"':'&quot;'})+'" color="#0563C1"><u>'+joined+'</u></a>' if url and joined else joined)
 return ''.join(pieces)

def export_pdf(body,key,client):
 profile=PROFILES.get(key,PROFILES['abm']);register_pdf_fonts();font=PDF_FONTS['Arial']
 boldfont=font+'Bold' if font=='LSArial' else 'Helvetica-Bold'
 styles=getSampleStyleSheet();col=colors.HexColor('#'+profile['heading']);sub=colors.HexColor('#'+profile['sub'])
 base=ParagraphStyle('LSBody',parent=styles['BodyText'],fontName=font,fontSize=9.3,leading=13,spaceAfter=6)
 heading=ParagraphStyle('LSHeading',parent=base,fontName=boldfont,fontSize=13,leading=17,textColor=col,spaceBefore=9,spaceAfter=6,keepWithNext=True)
 minor=ParagraphStyle('LSMinor',parent=heading,fontSize=10.5,leading=14,textColor=sub)
 title=ParagraphStyle('LSTitle',parent=heading,fontSize=17,leading=21,textColor=colors.white if profile['banner'] else col,alignment=1 if key in ('abm','advisory') else 0,spaceBefore=0,spaceAfter=0)
 cellstyle=ParagraphStyle('LSCell',parent=base,fontSize=8.5,leading=11,spaceAfter=0)
 pagesize=(8.268*inch,11.693*inch) if profile['page']=='a4' else (8.5*inch,11*inch)
 width=pagesize[0]-(profile['left']+profile['right'])*inch
 pieces=parse_blocks(body); title_text=category(key)['label']+' proposal'
 if pieces and pieces[0][0]=='heading':title_text=pieces.pop(0)[2]
 story=[]
 if profile['banner']:
  t=Table([[Paragraph(rich(title_text),title)]],colWidths=[width]);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#'+profile['banner'])),('LEFTPADDING',(0,0),(-1,-1),10),('RIGHTPADDING',(0,0),(-1,-1),10),('TOPPADDING',(0,0),(-1,-1),9),('BOTTOMPADDING',(0,0),(-1,-1),9)]));story.append(t);story.append(Spacer(1,12))
 else:
  story.append(Paragraph(rich(title_text),title));story.append(Spacer(1,8));story.append(Paragraph(escape('Prepared for: '+client+'  |  Prepared by: LeadStrategus Pvt. Ltd.'),base));story.append(Spacer(1,7))
 for b in pieces:
  if b[0]=='heading':story.append(Paragraph(rich(b[2]),minor if b[1]>=3 else heading))
  elif b[0]=='paragraph':story.append(Paragraph(rich(b[1]),base))
  elif b[0]=='bullet':story.append(Paragraph('• '+rich(b[1]),base))
  elif b[0]=='numbered':story.append(Paragraph(escape(b[1])+' '+rich(b[2]),base))
  elif b[0]=='table':
   rows=[[Paragraph(rich(x),cellstyle) for x in r] for r in b[1]]
   table=Table(rows,colWidths=[width/len(rows[0])]*len(rows[0]),repeatRows=1,hAlign='LEFT')
   table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#E7EDF2')),('GRID',(0,0),(-1,-1),.4,colors.HexColor('#9BAFBC')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]));story.extend([table,Spacer(1,8)])
 def decorate(canvas,doc):
  canvas.saveState();y=pagesize[1]-.48*inch
  if profile['logo']=='text':
   canvas.drawImage(str(LOGO),profile['left']*inch,y-2,width=1.2*inch,height=.28*inch,preserveAspectRatio=True,mask='auto')
   canvas.setFont(boldfont,8);canvas.setFillColor(col);canvas.drawString(profile['left']*inch+1.25*inch,y,' |  '+client.upper())
  else:
   x={'left':profile['left']*inch,'center':(pagesize[0]-1.2*inch)/2,'right':pagesize[0]-profile['right']*inch-1.2*inch}[profile['logo']]
   canvas.drawImage(str(LOGO),x,y-2,width=1.2*inch,height=.23*inch,preserveAspectRatio=True,mask='auto')
  canvas.setFont(font,7.5);canvas.setFillColor(colors.HexColor('#'+profile['footer']));canvas.drawCentredString(pagesize[0]/2,.36*inch,'LeadStrategus  |  '+client+'  |  '+str(doc.page));canvas.restoreState()
 out=BytesIO();SimpleDocTemplate(out,pagesize=pagesize,leftMargin=profile['left']*inch,rightMargin=profile['right']*inch,topMargin=.78*inch,bottomMargin=.65*inch,title='LeadStrategus proposal').build(story,onFirstPage=decorate,onLaterPages=decorate)
 return out.getvalue()
