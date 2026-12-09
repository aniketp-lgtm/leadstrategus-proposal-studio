"""Extract reference text and an approximate visual profile in memory.

Original file bytes are intentionally not persisted by this staging component.
"""
import base64, binascii, io, re, zipfile
from pathlib import Path
from collections import Counter
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.table import Table
from pypdf import PdfReader

MAX_BYTES=8*1024*1024
MAX_EXPANDED=80*1024*1024
DEFAULT={'width':8.268,'height':11.693,'left':.75,'right':.75,'top':.7,'bottom':.7,'font':'Arial','body_size':10.5,'heading_font':'Arial','heading_size':14,'heading_color':'203962','table_header':'E7EDF2','title_align':'left','header_align':'center'}
def bounded(v,default,low,high):
    try:return max(low,min(high,float(v)))
    except (TypeError,ValueError):return default

def extract_reference(filename,encoded,limit_chars=200000):
    name=Path(str(filename).replace('\\','/')).name[:200]
    if not name:raise ValueError('Choose a file.')
    if len(encoded)>((MAX_BYTES+2)//3)*4:raise ValueError('File exceeds 8 MB.')
    try:raw=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error):raise ValueError('Invalid file data.') from None
    if len(raw)>MAX_BYTES:raise ValueError('File exceeds 8 MB.')
    suffix=Path(name).suffix.lower();profile=None
    if suffix in ('.txt','.md'):
        try:text=raw.decode('utf-8-sig')
        except UnicodeDecodeError:text=raw.decode('cp1252')
    elif suffix=='.docx':
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if len(z.infolist())>5000 or sum(f.file_size for f in z.infolist())>MAX_EXPANDED:
                    raise ValueError('The document expands beyond the permitted size.')
            doc=Document(io.BytesIO(raw));lines=[]
            for e in doc.element.body.iterchildren():
                if e.tag==qn('w:p'):lines.append(Paragraph(e,doc).text)
                elif e.tag==qn('w:tbl'):
                    for row in Table(e,doc).rows:lines.append(' | '.join(cell.text.replace('\n','; ') for cell in row.cells))
            text='\n'.join(lines);profile=DEFAULT.copy();profile['source_type']='docx';section=doc.sections[0]
            for key,attr in [('width','page_width'),('height','page_height'),('left','left_margin'),('right','right_margin'),('top','top_margin'),('bottom','bottom_margin')]:
                value=getattr(section,attr,None)
                if value:profile[key]=bounded(value.inches,profile[key],4 if key in ('width','height') else .1,20 if key in ('width','height') else 3)
            normal=doc.styles['Normal'].font
            if normal.name:profile['font']=re.sub(r'[^A-Za-z0-9 ._-]','',normal.name)[:80] or 'Arial'
            if normal.size:profile['body_size']=bounded(normal.size.pt,10.5,8,18)
            try:
                h=doc.styles['Heading 1'].font
                if h.name:profile['heading_font']=re.sub(r'[^A-Za-z0-9 ._-]','',h.name)[:80] or 'Arial'
                if h.size:profile['heading_size']=bounded(h.size.pt,14,8,36)
                if h.color and h.color.rgb:profile['heading_color']=str(h.color.rgb)
            except KeyError:pass
            paragraphs=[p for p in doc.paragraphs if p.text.strip()]
            titles=[p for p in paragraphs if p.style and (p.style.name.lower().startswith('heading') or p.style.name.lower()=='title')]
            align={WD_ALIGN_PARAGRAPH.LEFT:'left',WD_ALIGN_PARAGRAPH.CENTER:'center',WD_ALIGN_PARAGRAPH.RIGHT:'right'}
            if titles:
                p=titles[0];profile['title_align']=align.get(p.alignment,'left')
                for run in p.runs:
                    if not run.text.strip():continue
                    if run.font.name:profile['heading_font']=re.sub(r'[^A-Za-z0-9 ._-]','',run.font.name)[:80] or 'Arial'
                    if run.font.size:profile['heading_size']=bounded(run.font.size.pt,14,8,36)
                    if run.font.color and run.font.color.rgb:profile['heading_color']=str(run.font.color.rgb)
                    break
            if doc.tables and doc.tables[0].rows:
                cell=doc.tables[0].rows[0].cells[0]
                shd=cell._tc.tcPr.find(qn('w:shd')) if cell._tc.tcPr is not None else None
                if shd is not None:
                    color=str(shd.get(qn('w:fill'),'')).upper()
                    if re.fullmatch(r'[A-F0-9]{6}',color):profile['table_header']=color
            for p in section.header.paragraphs:
                if any(run._element.xpath('.//w:drawing') for run in p.runs):
                    profile['header_align']=align.get(p.alignment,'center');break
            borders=section._sectPr.find(qn('w:pgBorders'))
            if borders is not None:
                sides={}
                for side in ('top','left','bottom','right'):
                    element=borders.find(qn('w:'+side))
                    if element is None:continue
                    val=element.get(qn('w:val'),'single');size=element.get(qn('w:sz'),'8');color=element.get(qn('w:color'),'000000').upper()
                    if val in ('single','double','dotted','dashed') and str(size).isdigit():
                        sides[side]={'val':val,'size':int(bounded(size,8,2,96)),'color':color if re.fullmatch(r'[A-F0-9]{6}',color) else '000000'}
                if sides:profile['page_borders']=sides
        except ValueError:raise
        except Exception:raise ValueError('Unable to read this Word file.') from None
    elif suffix=='.pdf':
        try:
            reader=PdfReader(io.BytesIO(raw))
            if reader.is_encrypted:raise ValueError('Upload an unlocked PDF.')
            if len(reader.pages)>300:raise ValueError('PDF exceeds 300 pages.')
            text='\n\n'.join(page.extract_text() or '' for page in reader.pages)
            if reader.pages:
                profile=DEFAULT.copy();profile['source_type']='pdf';page=reader.pages[0]
                profile['width']=bounded(float(page.mediabox.width)/72,DEFAULT['width'],4,20)
                profile['height']=bounded(float(page.mediabox.height)/72,DEFAULT['height'],4,20)
                samples=[]
                def visit(text,cm,tm,font,size):
                    if text and text.strip() and isinstance(size,(float,int)) and 5<=size<=60:
                        try:fontname=font.get('/BaseFont','') if font else ''
                        except Exception:fontname=''
                        fontname=re.sub(r'^[A-Z]{6}\+','',str(fontname)).lstrip('/')
                        fontname=re.sub(r'[^A-Za-z0-9 ._-]','',fontname)[:80] or 'Arial'
                        samples.append((len(text.strip()),float(size),fontname,float(tm[4])))
                try:page.extract_text(visitor_text=visit)
                except Exception:samples=[]
                if samples:
                    sizes=Counter();fonts=Counter()
                    for n,size,fontname,x in samples:sizes[round(size,1)]+=n;fonts[fontname]+=n
                    profile['body_size']=bounded(sizes.most_common(1)[0][0],10.5,8,18);profile['font']=fonts.most_common(1)[0][0]
                    heading=[size for _,size,_,_ in samples if size>=profile['body_size']*1.15]
                    if heading:profile['heading_size']=bounded(max(heading),14,10,30)
                    margins=[x/72 for _,_,_,x in samples if 0<x/72<2.5]
                    if margins:profile['left']=profile['right']=bounded(min(margins),.75,.35,1.5)
        except ValueError:raise
        except Exception:raise ValueError('Unable to read this PDF.') from None
    else:raise ValueError('Supported files are PDF, DOCX, TXT and Markdown.')
    if not text.strip():raise ValueError('No readable text found. Image-only PDFs need OCR.')
    if len(text)>limit_chars:raise ValueError(f'Document exceeds {limit_chars:,} characters; it was not truncated.')
    return {'name':name,'text':text,'visual_profile':profile}
