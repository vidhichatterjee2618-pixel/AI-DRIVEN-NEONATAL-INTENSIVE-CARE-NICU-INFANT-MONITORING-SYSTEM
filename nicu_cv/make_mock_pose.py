import json, math
src = "data/synthetic_test.jsonl"
out = "data/mock_pose.jsonl"
rows = [json.loads(l) for l in open(src, encoding="utf-8") if l.strip()][:900]
NAMES = ["nose","left_eye","right_eye","left_ear","right_ear","mouth_left","mouth_right",
         "left_shoulder","right_shoulder","left_elbow","right_elbow","left_wrist","right_wrist",
         "left_hip","right_hip","left_knee","right_knee","left_ankle","right_ankle"]
BASE = {
 "nose":(0.50,0.22,0.0),"left_eye":(0.47,0.21,0.01),"right_eye":(0.53,0.21,0.01),
 "left_ear":(0.45,0.22,0.0),"right_ear":(0.55,0.22,0.0),
 "mouth_left":(0.48,0.25,0.0),"mouth_right":(0.52,0.25,0.0),
 "left_shoulder":(0.40,0.36,0.0),"right_shoulder":(0.60,0.36,0.0),
 "left_elbow":(0.34,0.48,0.02),"right_elbow":(0.66,0.48,0.02),
 "left_wrist":(0.31,0.58,0.03),"right_wrist":(0.69,0.58,0.03),
 "left_hip":(0.42,0.60,0.0),"right_hip":(0.58,0.60,0.0),
 "left_knee":(0.40,0.74,0.01),"right_knee":(0.60,0.74,0.01),
 "left_ankle":(0.38,0.87,0.02),"right_ankle":(0.62,0.87,0.02),
}
with open(out,"w",encoding="utf-8") as f:
    for r in rows:
        t = r["monotonic"]
        bob = 0.012*math.sin(2*math.pi*0.75*t)
        lm = {}
        for k in NAMES:
            x,y,z = BASE[k]
            lm[k] = [round(x,4), round(y + bob*(1 if y < 0.6 else -0.4),4), round(z,4)]
        r["pose"] = {"detected": True, "mean_visibility": 0.93, "landmarks": lm,
                     "posture": "supine", "posture_score": 0.82,
                     "torso_angle_deg": 3.0, "shoulder_width_norm": 0.2, "jitter": 0.004}
        f.write(json.dumps(r)+"\n")
print("wrote", out, len(rows), "records")
