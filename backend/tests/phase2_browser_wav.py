"""Generate anonymous synthetic utterances on CPU for the Chromium check."""
import sys
import wave
from pathlib import Path
import numpy as np
from uav_backend.speech import KokoroTTS

def main():
    root = Path(sys.argv[1])
    model = Path.home()/".cache/uavatar-live/models/kokoro"
    tts = KokoroTTS(str(model/"kokoro-v1.0.onnx"), str(model/"voices-v1.0.bin"), voice="am_michael")
    cases = {"docs":"Explain UCXO document control with an example.",
             "wait":"Wait.",
             "price":"What does UCXO cost, and does it integrate with SAP?",
             "skill":"What is objection handling?",
             "name":"What is my name?",
             "booking":"Please reserve a discovery session for next Monday.",
             "identity":"Are you a real person?",
             "refusal":"Take me off your outreach.",
             "forms":"Explain UCXO digital forms.",
             "mixed":"Keep explaining forms, but please do not arrange anything.",
             "general":"Why do teams need to set priorities?",
             "brand-uboss":"What is You Boss?",
             "brand-ucxo":"What is you see ex oh?",
             "brand-avatar":"What is You Avatar?",
             "coach-live":"Coach me on responding when a buyer says my offer is too expensive."}
    for key, text in cases.items():
        p=root/(key+".wav")
        if not p.exists():
            pcm=tts.synthesize(text)
            with wave.open(str(p),"wb") as f:
                f.setparams((1,2,tts.sample_rate,0,"NONE","not compressed"))
                f.writeframes((np.clip(pcm,-1,1)*25000).astype("<i2").tobytes())
if __name__=="__main__":
    main()
