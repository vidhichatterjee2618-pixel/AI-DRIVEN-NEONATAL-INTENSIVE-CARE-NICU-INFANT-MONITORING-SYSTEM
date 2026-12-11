import asyncio, json, time, websockets

async def client():
    deadline = time.time() + 40
    while time.time() < deadline:
        try:
            async with websockets.connect("ws://127.0.0.1:8765") as ws:
                t0=time.time(); seen=0; alerts=0; snap=None
                first=None; firstalert=None
                while time.time()-t0 < 22:
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=8)
                    except asyncio.TimeoutError:
                        break
                    msg = json.loads(raw)
                    if msg["type"]=="snapshot": snap = msg["data"]
                    elif msg["type"]=="telemetry":
                        seen += 1
                        if seen==1: first = msg["data"]
                    elif msg["type"]=="alert":
                        alerts += 1
                        if firstalert is None: firstalert = msg["data"]
                print("SNAPSHOT keys:", sorted(snap.keys()) if snap else None)
                print("history rows in snapshot:", len(snap["history"]) if snap else 0)
                print("telemetry messages:", seen)
                print("alerts:", alerts)
                if first:
                    print("first telemetry rr:", first["respiration"]["rate_bpm"],
                          "roi_mode:", first["roi_mode"],
                          "stress:", first["stress"]["score"], first["stress"]["band"])
                if firstalert:
                    print("first alert:", firstalert["kind"], firstalert["severity"])
                return seen>0
        except Exception as e:
            await asyncio.sleep(0.5)
    return False

print("RESULT:", "OK" if asyncio.run(client()) else "FAIL")
