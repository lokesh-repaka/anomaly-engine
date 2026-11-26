import os
import shutil
import sys
import time
from huggingface_hub import hf_hub_download

print("Starting download of convaiinnovations/laya (model.safetensors ~803 MB)...")
start = time.time()

try:
    src_path = hf_hub_download(
        repo_id="convaiinnovations/laya",
        filename="model.safetensors",
        resume_download=True,
    )
    dest_path = os.path.join("models", "laya", "model.safetensors")
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    
    # If not already in destination, copy or link it
    if not os.path.exists(dest_path) or os.path.getsize(dest_path) != os.path.getsize(src_path):
        print(f"Copying {src_path} -> {dest_path}...")
        shutil.copyfile(src_path, dest_path)
    
    elapsed = round(time.time() - start, 2)
    size_mb = round(os.path.getsize(dest_path) / (1024 * 1024), 1)
    print(f"SUCCESS: Laya weights downloaded to {dest_path} ({size_mb} MB in {elapsed}s)")
except Exception as e:
    print(f"ERROR downloading weights: {e}", file=sys.stderr)
    sys.exit(1)
