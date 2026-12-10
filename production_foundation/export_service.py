"""Approved-proposal Word exports and configurable Word-to-PDF conversion."""
import io,os,re,json,shutil,subprocess,tempfile,threading
from pathlib import Path
import layouts,visual_layout
from reference_store import strip_internal_review

class ExportError(ValueError):pass

# A single LibreOffice worker limits memory pressure on small instances.
_libreoffice_slot=threading.BoundedSemaphore(1)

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

def _libreoffice_pdf(word_bytes):
    executable=shutil.which('libreoffice') or shutil.which('soffice')
    if not executable:raise ExportError('LibreOffice is not installed on the server; PDF export is unavailable.')
    if not _libreoffice_slot.acquire(timeout=30):
        raise ExportError('PDF export is busy. Please try again shortly.')
    try:
        with tempfile.TemporaryDirectory(prefix='leadstrategus-pdf-') as folder:
            directory=Path(folder);source=directory/'proposal.docx';output=directory/'proposal.pdf'
            source.write_bytes(word_bytes)
            profile=(directory/'profile').as_uri()
            # Do not pass API keys or database credentials to the converter.
            env={'HOME':str(directory),'PATH':os.defpath,'LANG':'C.UTF-8','TMPDIR':str(directory)}
            command=[executable,'-env:UserInstallation='+profile,'--headless','--nologo','--nodefault',
                     '--norestore','--convert-to','pdf:writer_pdf_Export','--outdir',str(directory),str(source)]
            try:
                result=subprocess.run(command,cwd=str(directory),env=env,stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=90,check=False)
            except subprocess.TimeoutExpired:raise ExportError('PDF conversion timed out. Please try again.') from None
            except OSError:raise ExportError('Unable to start LibreOffice for PDF conversion.') from None
            if result.returncode!=0 or not output.is_file():raise ExportError('LibreOffice could not convert the Word document to PDF.')
            if output.stat().st_size>50*1024*1024:raise ExportError('The converted PDF is too large.')
            data=output.read_bytes()
            if not data.startswith(b'%PDF-'):raise ExportError('LibreOffice returned an invalid PDF.')
            return data
    finally:_libreoffice_slot.release()

def make_pdf(word_bytes,converter=None):
    # Both engines convert the exact generated Word document.
    if converter is not None:return converter(word_bytes)
    engine=os.environ.get('PDF_ENGINE','aspose').strip().lower()
    if engine=='libreoffice':return _libreoffice_pdf(word_bytes)
    if engine!='aspose':raise ExportError('PDF converter is not configured correctly.')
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
