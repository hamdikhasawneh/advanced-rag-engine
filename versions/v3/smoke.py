from app import build_ui
from pipeline import Pipeline
from gradio_client import Client
import json, requests
ui=build_ui(Pipeline())
try:
 ui.queue().launch(server_name='127.0.0.1',server_port=7865,share=False,inbrowser=False,prevent_thread_lock=True,quiet=True,enable_monitoring=False)
 url='http://127.0.0.1:7865'
 assert requests.get(url,timeout=10).status_code==200
 client=Client(url,verbose=False)
 result=client.predict('What activates the heated exterior mirrors on my Mach-E?',[],api_name='/respond')
 chat=str(result)
 assert 'rear window' in chat.lower() and '17' in chat,chat
 from pathlib import Path
 Path('results/ui-smoke.json').write_text(json.dumps({'url':url,'http':200,'api':'/respond','reply':result},default=str),encoding='utf8')
 print('Gradio HTTP and chat event passed')
finally:
 ui.close()
