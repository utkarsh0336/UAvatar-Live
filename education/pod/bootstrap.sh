mkdir -p /workspace/in /workspace/out
cat > /workspace/xfer.py <<'EOF'
import http.server, os
TOK = os.environ['XTOK']
class H(http.server.BaseHTTPRequestHandler):
    def _ok(self, p):
        q = p.strip('/').split('/')
        return q if len(q) >= 2 and q[0] == TOK and '..' not in p else None
    def do_PUT(self):
        q = self._ok(self.path)
        if not q or len(q) != 2: self.send_response(404); self.end_headers(); return
        n = int(self.headers.get('Content-Length', 0)); d = self.rfile.read(n)
        open('/workspace/in/' + os.path.basename(q[1]), 'wb').write(d)
        self.send_response(200); self.end_headers(); self.wfile.write(b'saved %d\n' % len(d))
    def do_GET(self):
        q = self._ok(self.path)
        f = '/workspace/out/' + os.path.basename(q[-1]) if q and len(q) == 3 and q[1] == 'out' else None
        if not f or not os.path.isfile(f): self.send_response(404); self.end_headers(); return
        b = open(f, 'rb').read(); self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(('0.0.0.0', 8000), H).serve_forever()
EOF
cat > /workspace/setup.sh <<'EOF'
#!/bin/bash
exec > /workspace/setup.log 2>&1
cd /workspace
export PIP_BREAK_SYSTEM_PACKAGES=1 PIP_ROOT_USER_ACTION=ignore
pip install -q huggingface_hub hf_transfer
( git clone -q https://github.com/aigc-apps/VideoX-Fun.git && cd VideoX-Fun && git checkout -q 2f62475 && pip install -q einops safetensors timm tomesd torchdiffeq torchsde scikit-image opencv-python-headless omegaconf SentencePiece ftfy func_timeout "accelerate>=0.25.0" "diffusers>=0.30.1" "transformers>=4.46.2" "imageio[ffmpeg]" beautifulsoup4 librosa && echo PIP_DONE ) &
HF_HUB_ENABLE_HF_TRANSFER=1 python3 -c "from huggingface_hub import snapshot_download as s; s('alibaba-pai/Wan2.1-Fun-V1.1-14B-Control', local_dir='/workspace/Wan2.1-Fun-V1.1-14B-Control')" && echo DL_DONE
wait
mkdir -p /workspace/VideoX-Fun/models/Diffusion_Transformer
ln -sfn /workspace/Wan2.1-Fun-V1.1-14B-Control /workspace/VideoX-Fun/models/Diffusion_Transformer/Wan2.1-Fun-V1.1-14B-Control
echo SETUP_DONE
EOF
cat > /workspace/auto.sh <<'EOF'
#!/bin/bash
until grep -q SETUP_DONE /workspace/setup.log 2>/dev/null && [ -f /workspace/in/ready ]; do sleep 3; done
sed -i 's/\r$//' /workspace/in/*.sh /workspace/in/*.py
JOBS=$(cat /workspace/in/ready | tr -d '\r\n') bash /workspace/in/run_batch.sh
EOF
XTOK=__TOKEN__ nohup python3 /workspace/xfer.py > /workspace/xfer.log 2>&1 &
nohup bash /workspace/setup.sh > /dev/null 2>&1 &
nohup bash /workspace/auto.sh > /workspace/auto.log 2>&1 &
sleep 1; echo BOOT_OK; nvidia-smi --query-gpu=name --format=csv,noheader
