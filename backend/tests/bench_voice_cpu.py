"""Offline laptop A/B of Kokoro's ONNX thread pools with overlapping CPU STT."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from time import perf_counter
import json
import os
import threading

import numpy as np
import onnxruntime as ort
from kokoro_onnx import Kokoro
from uav_backend.speech import WhisperSTT, speech_pronunciation

base = Path.home()/".cache/uavatar-live/models"
model = str(base/"kokoro/kokoro-v1.0.onnx")
voices = str(base/"kokoro/voices-v1.0.bin")
lines = ("UCXO keeps approvals and records together.",
         "Pricing is not confirmed. We can review what you need.",
         "Authorized people decide when a revision gets released.",
         "Understood. I won't bring up a meeting.")


def init(threads, spin):
    o = ort.SessionOptions()
    o.intra_op_num_threads = threads
    o.inter_op_num_threads = 1
    o.add_session_config_entry("session.intra_op.allow_spinning", str(int(spin)))
    o.add_session_config_entry("session.inter_op.allow_spinning", str(int(spin)))
    sess = ort.InferenceSession(model, sess_options=o, providers=["CPUExecutionProvider"])
    return Kokoro.from_session(sess, voices)


def main():
    os.environ["WHISPER_CPU_THREADS"] = "4"
    stt = WhisperSTT(str(base/"whisper/base.en"))
    stt.warm()
    k = init(4, False)
    utter, sr = k.create("Could you explain how people approve a revision in UCXO?", voice="am_michael", lang="en-us")
    audio = np.interp(np.arange(round(len(utter)*16000/sr))*sr/16000, np.arange(len(utter)), utter)
    pcm = (np.clip(audio,-1,1)*32767).astype("<i2").tobytes()
    del k
    expected = []
    for threads, spin in [(4,True), (4,False), (2,False), (4,True)]:
        k=init(threads,spin)
        k.create("Hello.",voice="af_heart",lang="en-us")
        times=[]
        sts=[]
        same=[]
        for i,text in enumerate(lines):
            ready=threading.Barrier(2)
            def recognize():
                ready.wait(timeout=3)
                t=perf_counter()
                tr=stt.transcribe(pcm,16000)
                return round((perf_counter()-t)*1000), tr.text
            with ThreadPoolExecutor(max_workers=1) as pool:
                f=pool.submit(recognize)
                ready.wait(timeout=3)
                t=perf_counter()
                result, _=k.create(speech_pronunciation(text),voice="af_heart",lang="en-us")
                times.append(round((perf_counter()-t)*1000))
                took, transcript=f.result()
                sts.append(took)
            if len(expected)<len(lines):
                expected.append(result.copy())
            same.append(bool(expected[i].shape==result.shape and np.allclose(expected[i],result,atol=1e-5)))
        print(json.dumps({"threads":threads,"spinning":spin,"tts_ms":times,"tts_median":median(times),
                          "stt_ms":sts,"stt_median":median(sts),"matching_audio":same,"transcript":transcript}),flush=True)
        del k


if __name__=="__main__":
    main()
