"""Approved-proposal Word and Aspose PDF exports for the staging backend."""
import io,os,re,json
import layouts,visual_layout
from reference_store import strip_internal_review

class ExportError(ValueError):pass

def object_value(value):
    return json.loads(value) if isinstance(value,str) else (value or {})

def make_word(proposal):
    if not proposal.get('approved'):raise ExportError('Review and approve the current draft before export.')
    body=strip_internal_review(proposal.get('body') or '')
    if not body:raise ExportError('The proposal has no client-facing text to export.')
    analysis=object_value(proposal.get('analysis'));inputs=object_value(proposal.get('inputs'))
    category=analysis.get('category_id','abm');visual=(inputs.get('visual_reference') or {}).get('profile')
    if visual:
        return visual_layout.export_docx(body,category,proposal['client'],visual)
    return layouts.export_docx(body,category,proposal['client'])

def make_pdf(word_bytes,converter=None):
    # No silent fallback: a PDF must derive from the same Word layout.
    if converter is not None:return converter(word_bytes)
    try:import aspose.words as aw
    except ImportError:raise ExportError('Aspose.Words is not installed on the server; PDF export is unavailable.') from None
    license_path=os.environ.get('ASPOSE_WORDS_LICENSE_PATH','').strip()
    if license_path:
        try:aw.License().set_license(license_path)
        except Exception:raise ExportError('The Aspose.Words licence could not be loaded.') from None
    try:
        doc=aw.Document(io.BytesIO(word_bytes));out=io.BytesIO();doc.save(out,aw.SaveFormat.PDF);return out.getvalue()
    except Exception:raise ExportError('Aspose could not convert the Word file to PDF. Check server configuration.') from None

def filename(client,fmt):
    name=re.sub(r'[^A-Za-z0-9_-]+','_',client).strip('_')[:60] or 'Client'
    return f'LeadStrategus_{name}_Proposal.{fmt}'
