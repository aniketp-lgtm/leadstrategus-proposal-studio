"""Bound API request bodies, including chunked requests, before JSON parsing."""
from starlette.responses import JSONResponse

class RequestLimitMiddleware:
 def __init__(self,app,max_bytes=36*1024*1024):self.app=app;self.max_bytes=max_bytes
 async def __call__(self,scope,receive,send):
  if scope['type']!='http' or not scope.get('path','').startswith('/api/') or scope.get('method') in ('GET','HEAD','OPTIONS'):
   return await self.app(scope,receive,send)
  headers=[v for k,v in scope.get('headers',[]) if k.lower()==b'content-length']
  try:
   if len(headers)>1:raise ValueError()
   size=int(headers[0]) if headers else 0
   if size<0:raise ValueError()
  except ValueError:return await JSONResponse({'detail':'Invalid request size.'},status_code=400)(scope,receive,send)
  if size>self.max_bytes:return await JSONResponse({'detail':'Request is too large.'},status_code=413)(scope,receive,send)
  chunks=[];total=0
  while True:
   message=await receive()
   if message['type']=='http.disconnect':return
   chunk=message.get('body',b'');total+=len(chunk)
   if total>self.max_bytes:return await JSONResponse({'detail':'Request is too large.'},status_code=413)(scope,receive,send)
   chunks.append(chunk)
   if not message.get('more_body',False):break
  body=b''.join(chunks);sent=False
  async def replay():
   nonlocal sent
   if sent:return await receive()
   sent=True;return {'type':'http.request','body':body,'more_body':False}
  return await self.app(scope,replay,send)
