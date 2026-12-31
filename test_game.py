import asyncio
import json
import websockets

async def test_full_game():
    uri_base = "ws://127.0.0.1:7777"
    
    async with websockets.connect(f"{uri_base}/ws/host") as ws_host, \
               websockets.connect(f"{uri_base}/ws/player/p1") as ws_p1, \
               websockets.connect(f"{uri_base}/ws/player/p2") as ws_p2:
        
        # Flush initial host message
        await ws_host.recv()

        # 1. Players join
        await ws_p1.send(json.dumps({"action": "join", "name": "Саня"}))
        await ws_p2.send(json.dumps({"action": "join", "name": "Маша"}))
        await asyncio.sleep(0.3)
        
        # Read host state
        raw = await ws_host.recv()
        data = json.loads(raw)
        # Might be first or second join
        while len(data.get("state", {}).get("players", [])) < 2:
            raw = await ws_host.recv()
            data = json.loads(raw)

        players = data["state"]["players"]
        print(f"[TEST] Host registered players: {[p['name'] for p in players]}")
        assert len(players) == 2

        # 2. Host selects question: Theme 0, Question 0 (100 pts)
        print("[TEST] Host selects Theme 0, Question 0...")
        await ws_host.send(json.dumps({"action": "select_question", "theme_idx": 0, "q_idx": 0}))
        await asyncio.sleep(0.2)

        # Read player 1 state update
        p1_msg = json.loads(await ws_p1.recv())
        while not p1_msg.get("state", {}).get("current_question"):
            p1_msg = json.loads(await ws_p1.recv())

        q = p1_msg["state"]["current_question"]
        q_text = " ".join(b.get("value", "") for b in q["content"])
        print(f"[TEST] Question opened on phones: «{q_text}» (Цена: {q['price']})")
        assert q["price"] == 100
        assert p1_msg["state"]["buzzer"]["active"] is True

        # 3. Player 1 hits buzzer first!
        print("[TEST] Player 1 hits buzzer!")
        await ws_p1.send(json.dumps({"action": "buzz"}))
        await asyncio.sleep(0.2)

        # Host checks buzzer winner
        host_msg = json.loads(await ws_host.recv())
        while not host_msg.get("state", {}).get("buzzer", {}).get("winner_name"):
            host_msg = json.loads(await ws_host.recv())
        winner = host_msg["state"]["buzzer"]["winner_name"]
        print(f"[TEST] Host declared buzzer winner: {winner}")
        assert winner == "Саня"

        # 4. Host awards points to winner (+100)
        print("[TEST] Host awards +100 points to Саня...")
        await ws_host.send(json.dumps({
            "action": "award",
            "player_id": "p1",
            "points": 100,
            "correct": True
        }))
        await asyncio.sleep(0.2)

        # Verify score
        host_msg = json.loads(await ws_host.recv())
        while not any(p["name"] == "Саня" and p["score"] == 100 for p in host_msg.get("state", {}).get("players", [])):
            host_msg = json.loads(await ws_host.recv())

        p1_score = next(p["score"] for p in host_msg["state"]["players"] if p["name"] == "Саня")
        print(f"[TEST] Саня score after award: {p1_score}")
        assert p1_score == 100

        # 5. Host closes question
        await ws_host.send(json.dumps({"action": "close_question"}))
        await asyncio.sleep(0.2)
        print("[TEST] SUCCESS! Full game loop verified!")

if __name__ == "__main__":
    asyncio.run(test_full_game())
