"""Local process configuration; no package installation or global settings."""
import os, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parent
MODEL_CACHE=PROJECT/'granite_experiment/granite_rag_baseline/cache/huggingface/hub'
def configure():
    sys.dont_write_bytecode=True
    for key,part in {'TEMP':'tmp','TMP':'tmp','TMPDIR':'tmp','HF_HOME':'cache/huggingface','TORCH_HOME':'cache/torch','GRADIO_TEMP_DIR':'tmp/gradio','XDG_CACHE_HOME':'cache/xdg'}.items():
        p=ROOT/part;p.mkdir(parents=True,exist_ok=True);os.environ[key]=str(p)
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',GRADIO_ANALYTICS_ENABLED='False',PYTHONDONTWRITEBYTECODE='1')
    tempfile.tempdir=str(ROOT/'tmp')
def model_path(identifier):
    base=MODEL_CACHE/('models--'+identifier.replace('/','--'))/'snapshots'
    found=sorted(base.iterdir())
    if len(found)!=1:raise RuntimeError('Expected one existing pinned snapshot: '+identifier)
    return str(found[0])
