"""Resend adapter. Call only for an explicitly requested account workflow."""
import html,json
from urllib.request import Request,urlopen
from urllib.error import URLError,HTTPError

def create_sender(api_key,from_address,timeout=15):
 if not api_key or not from_address:raise ValueError('Resend API key and verified sender are required.')
 def send(recipient,subject,link):
  message={'from':from_address,'to':[recipient],'subject':subject,'html':'<p>'+html.escape(subject)+'</p><p><a href="'+html.escape(link,quote=True)+'">Continue securely</a></p><p>If you did not request this, you can ignore this email.</p>'}
  request=Request('https://api.resend.com/emails',data=json.dumps(message).encode(),headers={'Authorization':'Bearer '+api_key,'Content-Type':'application/json'},method='POST')
  try:
   with urlopen(request,timeout=timeout) as response:
    if response.status<200 or response.status>=300:raise RuntimeError('Email delivery was rejected.')
  except (HTTPError,URLError,TimeoutError):raise RuntimeError('Email delivery failed. Check Resend configuration.') from None
 return send
