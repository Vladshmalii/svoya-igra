import asyncio
import json
import websockets

async def test_interactives():
    uri_base = "ws://127.0.0.1:7777"

    async with websockets.connect(f"{uri_base}/ws/host") as ws_host, \
               websockets.connect(f"{uri_base}/ws/player/p_vlad") as ws_vlad, \
               websockets.connect(f"{uri_base}/ws/player/p_yulia") as ws_yulia, \
               websockets.connect(f"{uri_base}/ws/player/p_bashka") as ws_bashka, \
               websockets.connect(f"{uri_base}/ws/player/p_panya") as ws_panya:

        # Flush initial host message
        await ws_host.recv()

        # 1. Join all 4 players
        await ws_vlad.send(json.dumps({"action": "join", "name": "Влад"}))
        await ws_yulia.send(json.dumps({"action": "join", "name": "Юля"}))
        await ws_bashka.send(json.dumps({"action": "join", "name": "Башка"}))
        await ws_panya.send(json.dumps({"action": "join", "name": "Паня"}))
        await asyncio.sleep(0.3)

        # Read host state
        raw = await ws_host.recv()
        data = json.loads(raw)
        while len(data.get("state", {}).get("players", [])) < 4:
            raw = await ws_host.recv()
            data = json.loads(raw)

        players = [p["name"] for p in data["state"]["players"]]
        print(f"[TEST] 4 Players registered: {players}")
        assert set(players) == {"Влад", "Юля", "Башка", "Паня"}

        # 2. Host selects Music Question (Theme 2: Угадай Хит 2000+, Question 0)
        print("[TEST] Host selects Music Question 0...")
        await ws_host.send(json.dumps({"action": "select_question", "theme_idx": 2, "q_idx": 0}))
        await asyncio.sleep(0.2)

        p_msg = json.loads(await ws_vlad.recv())
        while not p_msg.get("state", {}).get("current_question"):
            p_msg = json.loads(await ws_vlad.recv())

        q = p_msg["state"]["current_question"]
        print(f"[TEST] Music Question audio path: {q['audio']}")
        assert q["audio"] == "/static/audio/track_1.mp3"

        # 3. Vlad hits buzzer first!
        print("[TEST] Vlad hits buzzer!")
        await ws_vlad.send(json.dumps({"action": "buzz"}))
        await asyncio.sleep(0.2)

        # 4. Vlad submits voice answer
        print("[TEST] Vlad submits voice answer: 'Максим - Знаешь ли ты'...")
        await ws_vlad.send(json.dumps({"action": "submit_answer", "text": "Максим - Знаешь ли ты"}))
        await asyncio.sleep(0.2)

        host_msg = json.loads(await ws_host.recv())
        while not host_msg.get("state", {}).get("last_answer"):
            host_msg = json.loads(await ws_host.recv())

        last_ans = host_msg["state"]["last_answer"]
        print(f"[TEST] Host received voice answer: {last_ans['player_name']} -> {last_ans['text']}")
        assert last_ans["player_name"] == "Влад"

        # 5. Host awards points to Vlad (+100)
        print("[TEST] Host awards +100 to Vlad...")
        await ws_host.send(json.dumps({
            "action": "award",
            "player_id": "p_vlad",
            "points": 100,
            "correct": True
        }))
        await asyncio.sleep(0.2)

        host_msg = json.loads(await ws_host.recv())
        picker = host_msg["state"]["picker"]["player_name"]
        print(f"[TEST] Winner declared as next topic picker: {picker}")
        assert picker == "Влад"

        # 6. Vlad selects next topic directly from his phone (Cars: Theme 3, Question 1: Supra)
        print("[TEST] Vlad picks Theme 3 (Cars), Question 1 from his phone!")
        await ws_vlad.send(json.dumps({
            "action": "select_question",
            "theme_idx": 3,
            "q_idx": 1
        }))
        await asyncio.sleep(0.2)

        host_msg = json.loads(await ws_host.recv())
        new_q = host_msg["state"]["current_question"]
        print(f"[TEST] New Question opened on TV by Vlad: «{new_q['question']}» (Image: {new_q['image']})")
        assert "supra" in new_q["image"]

        # 7. Bashka hits buzzer!
        print("[TEST] Bashka hits buzzer for KAMAZ animation!")
        await ws_bashka.send(json.dumps({"action": "buzz"}))
        await asyncio.sleep(0.2)

        host_msg = json.loads(await ws_host.recv())
        while not host_msg.get("state", {}).get("buzzer", {}).get("winner_name"):
            host_msg = json.loads(await ws_host.recv())
        winner = host_msg["state"]["buzzer"]["winner_name"]
        print(f"[TEST] Buzzer winner is: {winner} (Triggers KAMAZ!)")
        assert winner == "Башка"

        print("[TEST] ALL INTERACTIVE MECHANICS VERIFIED SUCCESSFULLY!")

if __name__ == "__main__":
    asyncio.run(test_interactives())
