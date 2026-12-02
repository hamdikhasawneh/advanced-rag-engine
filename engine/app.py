"""Driver Assistance Manual Assistant: Gradio interface for the five-manual v5 pipeline."""
from environment import configure, ROOT
configure()
import argparse, copy, sys, threading, time, traceback
import gradio as gr
import requests
from pipeline import Pipeline, MODEL_NAME

# Answer style -> (enhanced pipeline, natural composition). The inference
# backend (Ollama or Hugging Face) is a launch option (--planner), not a style.
MODES = {
    'Fast — Grounded answer': (True, False),
    'Natural — Experimental': (True, True),
    'Original v4 — Compatibility': (False, False),
}
DEFAULT_MODE = 'Fast — Grounded answer'
MODE_HELP = ("**Fast** (recommended): answers built from the manual passages, with page citations.  \n"
             "**Natural — Experimental**: also tries model-written wording, which is shown only if it passes "
             "verification; otherwise you get the Fast answer. Slower.  \n"
             "**Original v4**: the earlier pipeline, kept for comparison.")
EXAMPLES = [
    ('Explain a feature', 'How does adaptive cruise control work in the Porsche Cayenne?'),
    ('Compare vehicles', 'What is the difference between BMW and Ford Bronco driver assistance?'),
    ('Operating conditions', 'At what speeds is pedestrian and cyclist detection active on the Ford Mustang Mach-E?'),
    ('Safety limitations', 'What are the limitations of BMW Lane Keeping Assistant?'),
]
THINKING = '*Searching the manuals…*'

CSS = """
:root, .dark {
  --ink: #1d2433; --muted: #5b6475; --line: #e2e6ec; --panel: #ffffff; --ground: #f4f6f9; --accent: #1f3a5f;
}
body, gradio-app { background: var(--ground) !important; }
#actions-row { justify-content: flex-start; }
#new-chat { max-width: 180px; }
.gradio-container { background: var(--ground) !important; max-width: 1280px !important; margin: 0 auto !important;
  font-family: "Segoe UI", system-ui, -apple-system, sans-serif !important; color: var(--ink); }
#app-header { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;
  padding: 14px 4px 10px; border-bottom: 1px solid var(--line); margin-bottom: 6px; }
#app-header h1 { font-size: 1.25rem; font-weight: 650; margin: 0; color: var(--ink); letter-spacing: 0; }
#app-header p { margin: 2px 0 0; color: var(--muted); font-size: 0.9rem; }
.status-pill { display: inline-flex; align-items: center; gap: 6px; font-size: 0.8rem; color: #1e5b3a;
  background: #e8f4ec; border: 1px solid #c7e3d1; border-radius: 999px; padding: 4px 10px; white-space: nowrap; }
.status-pill::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: #2e8b57; }
.panel { background: var(--panel) !important; border: 1px solid var(--line) !important; border-radius: 10px !important; }
#chat { border: 1px solid var(--line) !important; border-radius: 10px !important; background: var(--panel) !important; }
#chat .message { font-size: 0.95rem; line-height: 1.55; }
#chat table { border-collapse: collapse; font-size: 0.85rem; margin: 8px 0; display: block; overflow-x: auto; max-width: 100%; }
#chat th, #chat td { border: 1px solid var(--line); padding: 6px 8px; vertical-align: top; text-align: left;
  min-width: 110px; word-break: normal; overflow-wrap: normal; hyphens: none; }
#chat th { background: #f0f3f7; font-weight: 600; }
#chat th:first-child, #chat td:first-child { white-space: nowrap; font-weight: 600; }
#chat em { color: var(--muted); }
#input-row { align-items: stretch; gap: 8px; }
#send-btn { background: var(--accent) !important; color: #fff !important; border: none !important; min-width: 92px; }
#side h3 { font-size: 0.8rem; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); margin: 4px 0 6px; }
.example-btn { justify-content: flex-start !important; text-align: left !important; font-weight: 400 !important;
  border: 1px solid var(--line) !important; background: var(--panel) !important; color: var(--ink) !important; }
.example-btn:hover { border-color: var(--accent) !important; }
#manuals-list ul { margin: 0; padding-left: 18px; font-size: 0.86rem; }
#manuals-list li { margin-bottom: 6px; }
#manuals-list small { color: var(--muted); }
footer { display: none !important; }
"""


def _header():
    return gr.HTML(
        '<div id="app-header"><div><h1>Driver Assistance Manual Assistant</h1>'
        '<p>Ask about driver-assistance features in five supplied vehicle documents. '
        'Answers cite the manual pages they come from.</p></div>'
        '<span class="status-pill">Running locally · offline</span></div>')


def _manuals_markdown(manuals):
    lines = []
    for manual in manuals:
        scope = manual.get('scope') or ''
        lines.append(f"- **{manual['vehicle']}** — {manual['name']}" + (f"  \n  <small>{scope}</small>" if scope else ''))
    return ("The assistant answers only from these documents. Some are quick-reference guides or excerpts, "
            "so a feature that is not described may still exist on the vehicle.\n\n" + "\n".join(lines))


def _friendly_error(exc):
    if isinstance(exc, requests.RequestException):
        return ("The local language service (Ollama) could not be reached. Make sure Ollama is running, "
                "then ask again.")
    if isinstance(exc, (FileNotFoundError, RuntimeError)) and 'model' in str(exc).lower():
        return "A required local model is unavailable. Please check the local model installation."
    return "Something went wrong while answering this question. Please try again or rephrase it."


def build_ui(pipeline, backend_label='Ollama'):
    active = {}
    lock = threading.Lock()

    def respond(message, history, mode, context, request: gr.Request):
        # `context` is this browser session's conversation state (gr.State):
        # never shared between sessions and cleared by New conversation.
        started = time.perf_counter()
        text = str(message or '').strip()
        history = list(history or [])
        if not text:
            yield '', history, gr.update(interactive=True), context
            return
        prior = copy.deepcopy(history)
        token = threading.Event()
        session = request.session_hash
        with lock:
            old = active.get(session)
            if old:
                old.set()
            active[session] = token
        history.append({'role': 'user', 'content': text})
        history.append({'role': 'assistant', 'content': THINKING})
        yield '', history, gr.update(interactive=False), context
        try:
            enhanced, natural = MODES.get(mode, MODES[DEFAULT_MODE])
            try:
                record = pipeline.ask(text, history=prior, cancelled=token.is_set, enhanced=enhanced, natural=natural,
                                      state=context)
                answer = record['answer']
                context = record.get('conversation_state', context)
            except Exception as exc:                                # shown to the user without internals
                traceback.print_exc(file=sys.stderr)
                answer = _friendly_error(exc)
            if token.is_set():
                return
            history[-1] = {'role': 'assistant',
                           'content': f"{answer}\n\n*Response time: {time.perf_counter() - started:.2f} s*"}
            yield '', history, gr.update(interactive=True), context
        finally:
            with lock:
                if active.get(session) is token:
                    active.pop(session, None)

    def reset(request: gr.Request):
        with lock:
            token = active.pop(request.session_hash, None)
            if token:
                token.set()
        return '', [], gr.update(interactive=True), None              # clears the conversation state

    with gr.Blocks(title='Driver Assistance Manual Assistant', analytics_enabled=False) as ui:
        _header()
        with gr.Row(equal_height=False):
            with gr.Column(scale=3, min_width=420):
                chat = gr.Chatbot(value=[], elem_id='chat', show_label=False, height='64vh',
                                  placeholder='Ask a question about the supplied manuals to get started.',
                                  buttons=['copy'])
                with gr.Row(elem_id='input-row'):
                    question = gr.Textbox(placeholder='Ask about a feature, a comparison, operating conditions or limitations…',
                                          show_label=False, container=False, scale=8, lines=1, max_lines=4,
                                          elem_id='question-box')
                    send = gr.Button('Send', elem_id='send-btn', scale=1)
                with gr.Row(elem_id='actions-row'):
                    clear = gr.Button('↺ New conversation', size='sm', variant='secondary', elem_id='new-chat',
                                      scale=0, min_width=170)
            with gr.Column(scale=1, min_width=260, elem_id='side'):
                gr.HTML('<h3>Try asking</h3>')
                example_buttons = [(gr.Button(q, size='sm', elem_classes=['example-btn']), q) for _, q in EXAMPLES]
                with gr.Accordion('Supported documents (5)', open=False, elem_id='manuals-acc'):
                    gr.Markdown(_manuals_markdown(pipeline.manuals), elem_id='manuals-list')
                with gr.Accordion('Answer mode and settings', open=False, elem_id='settings-acc'):
                    mode = gr.Radio(list(MODES), value=DEFAULT_MODE, show_label=False, elem_id='mode-radio')
                    gr.Markdown(MODE_HELP)
                    gr.Markdown(f"<small>Inference backend: {backend_label} ({MODEL_NAME if backend_label == 'Ollama' else 'local Transformers'}). "
                                "Change it at launch with <code>--planner</code>.</small>")
        context = gr.State(None)                                     # per-session conversation state
        outputs = [question, chat, send, context]
        inputs = [question, chat, mode, context]
        common = dict(outputs=outputs, concurrency_id='five-manual-qwen', concurrency_limit=1,
                      show_progress='hidden', trigger_mode='once')
        events = [send.click(respond, inputs=inputs, **common),
                  question.submit(respond, inputs=inputs, **common)]
        for button, text in example_buttons:
            events.append(button.click(lambda t=text: t, outputs=question, queue=False)
                          .then(respond, inputs=inputs, **common))
        clear.click(reset, outputs=outputs, cancels=events, queue=False)
    return ui


if __name__ == '__main__':
    a = argparse.ArgumentParser()
    a.add_argument('--port', type=int, default=7866)
    a.add_argument('--planner', choices=('ollama', 'huggingface'), default='ollama')
    a.add_argument('--natural', action='store_true',
                   help='Default for programmatic calls only; the interface chooses the mode per question.')
    args = a.parse_args()
    pipeline = Pipeline(planner=args.planner, natural=args.natural)
    ui = build_ui(pipeline, 'Ollama' if args.planner == 'ollama' else 'Hugging Face')
    ui.queue(max_size=8, default_concurrency_limit=1)
    theme = gr.themes.Base(primary_hue='slate', neutral_hue='slate',
                           font=['Segoe UI', 'system-ui', 'sans-serif'], font_mono=['Consolas', 'monospace'])
    ui.launch(server_name='127.0.0.1', server_port=args.port, share=False, inbrowser=False,
              enable_monitoring=False, css=CSS, theme=theme)
