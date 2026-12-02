"""Isolated five-manual Qwen UI using the existing floating Gradio layout."""
from environment import configure,ROOT
configure()
import argparse,copy,html,threading,time
import gradio as gr
from original_ui_assets import PREMIUM_CSS,LANDING_HTML,HEADER_HTML
from pipeline import Pipeline
def build_ui(pipeline):
    active={};lock=threading.Lock()
    def respond(message,history,request:gr.Request):
        started=time.perf_counter();text=str(message or '').strip();history=list(history or [])
        if not text:
            yield '',history,gr.update(interactive=True);return
        prior=copy.deepcopy(history);token=threading.Event();session=request.session_hash
        with lock:
            old=active.get(session)
            if old:old.set()
            active[session]=token
        history.append({'role':'user','content':html.escape(text,quote=False)})
        yield '',history,gr.update(interactive=False)
        try:
            record=pipeline.ask(text,history=prior,cancelled=token.is_set)
            if token.is_set():return
            answer=html.escape(record['answer'],quote=False)
            history.append({'role':'assistant','content':answer+'\n\n<small class="processing-time">Processing time: '+f'{time.perf_counter()-started:.2f}'+' s</small>'})
            yield '',history,gr.update(interactive=True)
        finally:
            with lock:
                if active.get(session) is token:active.pop(session,None)
    def reset(request:gr.Request):
        with lock:
            token=active.pop(request.session_hash,None)
            if token:token.set()
        return '',[],gr.update(interactive=True)
    def toggle(opened):
        return not opened,gr.update(visible=not opened),gr.update(visible=opened)
    with gr.Blocks(title='Adaptive Five-Manual Qwen Assistant',analytics_enabled=False) as ui:
        opened=gr.State(False)
        gr.HTML(LANDING_HTML.replace('Toyota Land Cruiser','Five-Manual Vehicle').replace('Toyota','Vehicle'))
        with gr.Column(visible=False,elem_id='premium-widget') as window:
            gr.HTML(HEADER_HTML.replace('Toyota Land Cruiser','Five-Manual Vehicle').replace('Toyota','Vehicle'))
            chat=gr.Chatbot(value=[],elem_id='premium-chat',show_label=False,height=350,sanitize_html=False)
            with gr.Row(elem_id='premium-input-row'):
                question=gr.Textbox(placeholder='Ask about any of the five manuals...',show_label=False,container=False,scale=8)
                send=gr.Button('\u27a4',elem_id='premium-send',variant='primary',scale=1)
            with gr.Row(elem_id='premium-actions'):
                clear=gr.Button('New conversation',size='sm');close=gr.Button('Minimize',size='sm')
        with gr.Column(visible=True,elem_id='premium-launcher') as launcher:
            open_chat=gr.Button('\u2726 Ask Vehicle Assistant')
        open_chat.click(toggle,inputs=opened,outputs=[opened,window,launcher]);close.click(toggle,inputs=opened,outputs=[opened,window,launcher])
        outputs=[question,chat,send]
        click=send.click(respond,inputs=[question,chat],outputs=outputs,concurrency_id='five-manual-qwen',concurrency_limit=1,show_progress='hidden',trigger_mode='once')
        submit=question.submit(respond,inputs=[question,chat],outputs=outputs,concurrency_id='five-manual-qwen',concurrency_limit=1,show_progress='hidden',trigger_mode='once')
        clear.click(reset,outputs=outputs,cancels=[click,submit],queue=False)
    return ui
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--port',type=int,default=7866);args=a.parse_args()
    pipeline=Pipeline();ui=build_ui(pipeline);ui.queue(max_size=8,default_concurrency_limit=1)
    ui.launch(server_name='127.0.0.1',server_port=args.port,share=False,inbrowser=False,enable_monitoring=False,css=PREMIUM_CSS)
