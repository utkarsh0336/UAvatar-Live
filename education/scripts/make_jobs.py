"""Build the Ditto job list + timing table used by the page."""
import json
E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
T = f"{E}/build/tts"
lines = json.load(open(f"{E}/build/lesson_lines.json"))
man = {m["id"]: m for m in json.load(open(f"{T}/manifest.json"))}
jobs, timing = [], {}
for L in lines:
    d = man[L["id"]]["dur"]
    j = {"id": L["id"], "wav": f"{T}/{L['id']}.wav"}
    tm = {"dur": d, "kind": L["kind"], "target": L["target"]}
    if L["kind"] == "write":
        w = min(4.0, max(1.6, 0.5 * d)); t0 = 0.25; t1 = min(d - 0.6, t0 + w)
        j["look"] = [[t0, t1, 20, 0, 0]]; tm["write"] = [round(t0 + 0.3, 2), round(t1, 2)]
    elif L["kind"] == "point":
        j["look"] = [[0.0, 1.5, 16, 0, 0]]; tm["point"] = [0.2, 1.3]
    jobs.append(j); timing[L["id"]] = tm
for x in ["yes_go", "think", "back"]:
    jobs.append({"id": x, "wav": f"{T}/{x}.wav"}); timing[x] = {"dur": man[x]["dur"], "kind": "phrase"}
jobs.append({"id": "idle", "wav": f"{T}/sil12.wav", "silent": True}); timing["idle"] = {"dur": 12.0, "kind": "idle"}
jobs.append({"id": "listen", "wav": f"{T}/sil8.wav", "silent": True, "look": [[0.3, 7.6, 0, 0, -5]],
             "nod": [[2.0, 3], [5.2, 2.5]]}); timing["listen"] = {"dur": 8.0, "kind": "listen"}
json.dump(jobs, open(f"{E}/build/jobs_all.json", "w"), indent=1)
json.dump(timing, open(f"{E}/build/timing.json", "w"), indent=1)
print(len(jobs), "jobs,", round(sum(t["dur"] for t in timing.values()), 1), "s of video")
