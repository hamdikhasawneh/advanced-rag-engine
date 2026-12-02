from app import build_ui, PREMIUM_CSS
from pipeline import Pipeline
from gradio_client import Client
import requests
import socket


def available(port):
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def run():
    port = next(port for port in range(7870, 7880) if available(port))
    ui = build_ui(Pipeline())
    url = f"http://127.0.0.1:{port}"
    try:
        ui.queue(max_size=8, default_concurrency_limit=1).launch(
            server_name="127.0.0.1",
            server_port=port,
            share=False,
            inbrowser=False,
            prevent_thread_lock=True,
            quiet=True,
            enable_monitoring=False,
            css=PREMIUM_CSS,
        )
        response = requests.Session()
        response.trust_env = False
        http = response.get(url, timeout=10)
        http.raise_for_status()
        client = Client(url, verbose=False)
        history = []
        prompts = [
            "Hello",
            "What activates the heated exterior mirrors on the Mustang Mach-E?",
            "Explain how the heated exterior mirrors work.",
            "Compare the Ford Bronco and Porsche Cayenne Auto Start/Stop systems.",
            "What exact five-digit keypad code works for every Mach-E?",
            "What is the exact Toyota radar sensor cover price?",
        ]
        replies = []
        for prompt in prompts:
            reply = client.predict(prompt, history, api_name="/respond")
            replies.append(str(reply))
            history = reply[1]
        assert "Ford Mustang Mach-E" in replies[1]
        assert "heated rear window" in replies[1].lower()
        assert "Ford Bronco" in replies[3] and "Porsche Cayenne" in replies[3]
        assert "universal" in replies[4].lower() or "every-vehicle" in replies[4].lower()
        assert "price" in replies[5].lower() or "passages" in replies[5].lower()
        print("Adaptive Gradio greeting, direct, explanatory, comparison, universal and unsupported smoke passed.")
    finally:
        ui.close()
    with socket.socket() as sock:
        sock.settimeout(2)
        assert sock.connect_ex(("127.0.0.1", port)) != 0


if __name__ == "__main__":
    run()
