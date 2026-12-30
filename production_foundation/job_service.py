"""In-process staging runner. Interrupted calls are not replayed automatically."""
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore,Event,Thread
import generation_workflow
import revision_workflow
from reference_store import choose_references

# Fixed, data-free messages that are safe to show to the user as written.
SAFE_MESSAGES={'No reference examples are available for the selected category.',
 'The revised section did not preserve its heading; no changes were saved.',
 'The selected section must occur exactly once in the saved draft.',
 'No revision text was returned.'}

class JobRunner:
    def __init__(self,store,reference_store,claude,research,workers=2,output_tokens=64000,run_graph=None,run_prepare=None,run_draft=None):
        self.store=store;self.references=reference_store;self.claude=claude;self.research=research
        self.slots=BoundedSemaphore(workers);self.pool=ThreadPoolExecutor(max_workers=workers,thread_name_prefix='generation')
        self.output_tokens=output_tokens;self.run_graph=run_graph or generation_workflow.run
        self.run_prepare=run_prepare or generation_workflow.run_prepare;self.run_draft=run_draft or generation_workflow.run_draft
    def submit(self,user_id,workspace_id,client,payload,uploads=None):
        # Reject excess work instead of allowing an unbounded, non-durable queue.
        if not self.slots.acquire(blocking=False):raise RuntimeError('The generator is busy. Try again when a job finishes.')
        created=None;scheduled=False
        try:
            created=self.store.create(user_id,workspace_id,client,payload,uploads)
            if not created:return None
            self.pool.submit(self._execute,created['job_id']);scheduled=True
            return created
        except Exception:
            if created:self.store.fail(created['job_id'],'Unable to start the generation job. Your draft remains saved.')
            raise
        finally:
            if not scheduled:self.slots.release()
    def submit_revision(self,user_id,proposal_id,version,kind,payload):
        if not self.slots.acquire(blocking=False):raise RuntimeError('The generator is busy. Try again when a job finishes.')
        created=None;scheduled=False
        try:
            created=self.store.create_revision(user_id,proposal_id,version,kind,payload)
            if not created:return None
            self.pool.submit(self._execute,created['job_id']);scheduled=True
            return created
        except Exception:
            if created:self.store.fail(created['job_id'],'Unable to start the revision. Your draft remains saved.')
            raise
        finally:
            if not scheduled:self.slots.release()
    def resume(self,user_id,job_id,confirmed=None):
        if not self.slots.acquire(blocking=False):raise RuntimeError('The generator is busy. Try again when a job finishes.')
        resumed=False;scheduled=False
        try:
            resumed=self.store.resume(user_id,job_id,confirmed)
            if not resumed:return False
            self.pool.submit(self._execute,job_id);scheduled=True
            return True
        except Exception:
            if resumed:self.store.fail(job_id,'Unable to continue generation. Your draft remains saved.')
            raise
        finally:
            if not scheduled:self.slots.release()
    def _execute(self,job_id):
        stopped=Event();heartbeat_thread=None
        def beat():
            while not stopped.wait(60):
                try:
                    if not self.store.heartbeat(job_id):return
                except Exception:return
        try:
            job=self.store.claim(job_id)
            if not job:return
            heartbeat_thread=Thread(target=beat,daemon=True);heartbeat_thread.start()
            progress=lambda message:self.store.progress(job_id,message)
            if job['kind']=='prepare':
                payload=dict(job['inputs']);payload['client']=job['client']
                state=self.run_prepare(payload,self.claude,self.references,self.research,progress=progress,output_tokens=self.output_tokens)
                selection=payload['reference_selection'];plan=state['analysis']
                candidates=self.references.candidates(plan['category_id']) if selection['mode']=='automatic' else []
                refs=choose_references(plan,selection,candidates)
                self.store.save_preview(job_id,job,plan,refs,state['research'],state['warnings'])
                return
            if job['kind']=='draft':
                selection=dict(job['inputs']['reference_selection'])
                selection['frozen_references']=job['inputs']['reference_snapshot']
                # Specific references are already a frozen selection; automatic references are frozen at review.
                if selection['mode'] in ('single','specific'):selection['references']=selection['frozen_references']
                payload={'client':job['client'],'materials':job['inputs']['materials'],
                    'working_material':job['analysis'].get('extracted_notes') or job['inputs']['materials'],
                    'analysis':job['analysis'],'research_enabled':job['inputs']['research_enabled'],'reference_selection':selection,
                    'research':job['research'],'warnings':job['warnings']}
                result=self.run_draft(payload,self.claude,self.references,self.research,progress=progress,output_tokens=self.output_tokens)
            elif job['kind']=='generation':
                payload=dict(job['inputs']);payload['client']=job['client']
                result=self.run_graph(payload,self.claude,self.references,self.research,progress=progress,output_tokens=self.output_tokens)
            else:result=revision_workflow.run_revision(job,self.claude,self.references,progress,self.output_tokens)
            self.store.finish(job_id,job,result)
        except Exception as exc:
            # Do not save untrusted exception text, client data or secrets in job errors.
            message=str(exc)
            if isinstance(exc,ValueError) and (message.startswith('Claude:') or message.startswith('Claude reached the ') or message.startswith('Claude input is ') or message in SAFE_MESSAGES):
                safe=message[:400]
            else:safe='Generation failed. Your draft and client input remain saved; check the provider settings and retry.'
            try:self.store.fail(job_id,safe)
            except Exception:pass
        finally:
            stopped.set()
            if heartbeat_thread:heartbeat_thread.join(timeout=1)
            self.slots.release()
