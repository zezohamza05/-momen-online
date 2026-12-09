#!/usr/bin/env python3
"""
Flip 7 — Local Wi-Fi / Hotspot Multiplayer Server (v2 with Skrew-style Reveal Events)
Zero external dependencies (Python 3 standard library only).
Run: python3 server.py
"""

import json
import os
import random
import secrets
import socket
import threading
import time
from urllib.parse import parse_qs
from datetime import datetime, timezone, timedelta

ADMIN_KEY = "ziadshamad"
CAIRO_TZ = timezone(timedelta(hours=2))
SERVER_STARTED_AT = datetime.now(CAIRO_TZ).strftime("%Y-%m-%d %I:%M %p")
STATS = {
    "totalVisits": 0,
    "totalRoomsCreated": 0,
    "totalGamesStarted": 0,
    "activeSessions": {},  # ip -> last_seen_ts
    "activity": [],        # list of {time, icon, text}
}

def cairo_now_str():
    return datetime.now(CAIRO_TZ).strftime("%I:%M:%S %p — %d/%m")

def log_activity(icon, text):
    STATS["activity"].insert(0, {"time": cairo_now_str(), "icon": icon, "text": text})
    if len(STATS["activity"]) > 150:
        STATS["activity"].pop()

def render_admin_html(key):
    return f'''<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>لوحة متابعة 7MOMEN</title>
  <style>
    * {{ box-sizing: border-box; font-family: 'Segoe UI', Tahoma, Arial, sans-serif; }}
    body {{ margin: 0; min-height: 100vh; background: #07191b; color: #f8fafc; padding: 16px; }}
    .wrap {{ max-width: 960px; margin: 0 auto; }}
    h1 {{ margin: 0 0 4px; color: #f5c451; font-size: 22px; }}
    .sub {{ font-size: 12px; color: #99d5cf; margin: 0 0 16px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin-bottom: 16px; }}
    .kpi {{ background: rgba(16, 48, 52, 0.85); border: 1px solid rgba(255,255,255,0.12); border-radius: 14px; padding: 14px; text-align: center; }}
    .kpi .num {{ font-size: 28px; font-weight: 900; color: #f5c451; }}
    .kpi .lbl {{ font-size: 12px; color: #99d5cf; margin-top: 4px; font-weight: 700; }}
    .panel {{ background: rgba(10, 30, 33, 0.85); border: 1px solid rgba(255,255,255,0.12); border-radius: 16px; padding: 14px; margin-bottom: 14px; }}
    .panel h2 {{ margin: 0 0 10px; font-size: 15px; color: #34d399; }}
    .room-item {{ padding: 10px; border-radius: 11px; background: rgba(0,0,0,0.3); border: 1px solid rgba(255,255,255,0.08); margin-bottom: 8px; }}
    .log-row {{ display: flex; justify-content: space-between; gap: 10px; padding: 7px 0; border-bottom: 1px solid rgba(255,255,255,0.06); font-size: 13px; }}
    .log-time {{ color: #f5c451; font-size: 11px; white-space: nowrap; direction: ltr; }}
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 800; background: rgba(52,211,153,0.2); color: #34d399; }}
    .empty {{ text-align: center; color: #99d5cf; opacity: 0.7; font-size: 13px; padding: 10px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>📊 لوحة متابعة لعبة 7MOMEN</h1>
    <p class="sub">تحديث تلقائي كل 5 ثواني • بداية تشغيل السيرفر: <span id="started">—</span></p>
    <div class="grid">
      <div class="kpi"><div class="num" id="k-online">0</div><div class="lbl">فاتحين دلوقتي</div></div>
      <div class="kpi"><div class="num" id="k-rooms">0</div><div class="lbl">رومات شغالة</div></div>
      <div class="kpi"><div class="num" id="k-visits">0</div><div class="lbl">إجمالي الزيارات</div></div>
      <div class="kpi"><div class="num" id="k-games">0</div><div class="lbl">جيمات اتلعبت</div></div>
    </div>
    <div class="panel">
      <h2>🎮 الرومات المفتوحة دلوقتي</h2>
      <div id="rooms-box" class="empty">مفيش رومات مفتوحة حالياً</div>
    </div>
    <div class="panel">
      <h2>🕒 سجل الدخول والنشاط (توقيت مصر)</h2>
      <div id="logs-box" class="empty">مفيش نشاط لسه</div>
    </div>
  </div>
  <script>
    const KEY = {json.dumps(key)};
    function esc(s) {{ return String(s).replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c])); }}
    async function refresh() {{
      try {{
        const r = await fetch('/api/admin/stats?key=' + encodeURIComponent(KEY));
        if (!r.ok) return;
        const d = await r.json();
        document.getElementById('started').textContent = d.startedAt;
        document.getElementById('k-online').textContent = d.onlineNow;
        document.getElementById('k-rooms').textContent = d.activeRooms.length;
        document.getElementById('k-visits').textContent = d.totalVisits;
        document.getElementById('k-games').textContent = d.totalGamesStarted;
        const rb = document.getElementById('rooms-box');
        if (!d.activeRooms.length) {{
          rb.innerHTML = '<div class="empty">مفيش رومات مفتوحة حالياً</div>';
        }} else {{
          rb.innerHTML = d.activeRooms.map(rm => `
            <div class="room-item">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                <strong>${{esc(rm.roomName)}} (كود: ${{esc(rm.code)}})</strong>
                <span class="badge">${{rm.phase === 'waiting' ? 'في الانتظار' : 'الجولة ' + rm.round}} • ${{rm.players.length}} لاعبين</span>
              </div>
              <div style="font-size:12px;color:#99d5cf;margin-top:6px;">
                اللاعبون: ${{rm.players.map(p => esc(p.name) + ' (' + p.totalScore + ')').join(' ، ')}}
              </div>
            </div>
          `).join('');
        }}
        const lb = document.getElementById('logs-box');
        if (!d.activity.length) {{
          lb.innerHTML = '<div class="empty">مفيش نشاط لسه</div>';
        }} else {{
          lb.innerHTML = d.activity.map(a => `
            <div class="log-row">
              <div>${{a.icon}} ${{esc(a.text)}}</div>
              <div class="log-time">${{esc(a.time)}}</div>
            </div>
          `).join('');
        }}
      }} catch (_) {{}}
    }}
    refresh();
    setInterval(refresh, 5000);
  </script>
</body>
</html>'''

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

PORT = int(os.environ.get("PORT", "8000"))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INDEX_PATH = os.path.join(BASE_DIR, "index.html")
AUDIO_DIR = os.path.join(BASE_DIR, "audio")

ROOMS = {}
ROOMS_LOCK = threading.Lock()

ARABIC_NUMS = {
    0: "زيرو", 1: "واحد", 2: "اتنين", 3: "تلاتة", 4: "أربعة",
    5: "خمسة", 6: "ستة", 7: "سبعة", 8: "تمانية", 9: "تسعة",
    10: "عشرة", 11: "حداشر", 12: "اتناشر",
}


def get_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"


def create_official_deck():
    cards = []
    uid = 1
    cards.append({"id": uid, "type": "number", "value": 0, "key": "num_0", "label": "0"})
    uid += 1
    for n in range(1, 13):
        for _ in range(n):
            cards.append({"id": uid, "type": "number", "value": n, "key": f"num_{n}", "label": str(n)})
            uid += 1
    for val in (2, 4, 6, 8, 10):
        cards.append({"id": uid, "type": "modifier", "modType": "add", "value": val, "key": f"mod_+{val}", "label": f"+{val}"})
        uid += 1
    cards.append({"id": uid, "type": "modifier", "modType": "x2", "value": 2, "key": "mod_x2", "label": "x2"})
    uid += 1
    for _ in range(3):
        cards.append({"id": uid, "type": "action", "actionType": "second_chance", "key": "act_second_chance", "label": "فرصة تانية"})
        uid += 1
        cards.append({"id": uid, "type": "action", "actionType": "freeze", "key": "act_freeze", "label": "تجميد"})
        uid += 1
        cards.append({"id": uid, "type": "action", "actionType": "flip_three", "key": "act_flip_three", "label": "اسحب 3 كروت"})
        uid += 1
    random.shuffle(cards)
    return cards


def calc_round_score(player):
    if player["status"] == "busted":
        return {"numSum": 0, "afterX2": 0, "addBonus": 0, "flip7Bonus": 0, "total": 0, "hasX2": False}
    num_sum = sum(c["value"] for c in player["numbers"])
    has_x2 = any(m["modType"] == "x2" for m in player["modifiers"])
    after_x2 = num_sum * 2 if has_x2 else num_sum
    add_bonus = sum(m["value"] for m in player["modifiers"] if m["modType"] == "add")
    flip7_bonus = 15 if len(player["numbers"]) >= 7 else 0
    return {
        "numSum": num_sum,
        "afterX2": after_x2,
        "addBonus": add_bonus,
        "flip7Bonus": flip7_bonus,
        "total": after_x2 + add_bonus + flip7_bonus,
        "hasX2": has_x2,
    }


def add_log(room, text):
    room["logs"].insert(0, text)
    if len(room["logs"]) > 40:
        room["logs"].pop()
    room["liveMessage"] = text


def push_event(room, kind, **kwargs):
    room["nextEventId"] += 1
    ev = {"id": room["nextEventId"], "kind": kind}
    ev.update(kwargs)
    room["events"].append(ev)
    if len(room["events"]) > 30:
        room["events"] = room["events"][-30:]


def draw_card(room):
    if not room["deck"]:
        if not room["discard"]:
            return None
        room["deck"] = room["discard"][:]
        random.shuffle(room["deck"])
        room["discard"] = []
        add_log(room, "تم إعادة تفنيط الكروت المستعملة.")
    return room["deck"].pop()


def active_players(room):
    return [p for p in room["players"] if p["status"] == "active"]


def is_round_over(room):
    if any(p["status"] == "flip7" for p in room["players"]):
        return True
    return len(active_players(room)) == 0


def find_next_active(room, from_idx):
    n = len(room["players"])
    for step in range(1, n + 1):
        idx = (from_idx + step) % n
        if room["players"][idx]["status"] == "active":
            return idx
    return -1


def finish_round(room):
    room["pendingAction"] = None
    room["dealQueue"] = []
    room["queuedActions"] = []
    room["phase"] = "round_end"

    rows = []
    for p in room["players"]:
        sc = calc_round_score(p)
        p["totalScore"] += sc["total"]
        rows.append({"playerId": p["id"], "name": p["name"], "status": p["status"], "score": sc, "totalScore": p["totalScore"]})

    room["lastRoundSummary"] = rows
    winners = [p for p in room["players"] if p["totalScore"] >= room["targetScore"]]
    if winners:
        room["phase"] = "game_over"
        champion = max(room["players"], key=lambda x: x["totalScore"])
        room["championName"] = champion["name"]
        add_log(room, f"🏆 مبروك {champion['name']} كسب الجيم بـ {champion['totalScore']} نقطة!")
        push_event(
            room,
            "win",
            cardKey="num_7",
            audioKey="ev_win",
            callName=champion["name"],
            title=f"مبروك يا {champion['name']}!",
            subtitle=f"كسب الجيم بـ {champion['totalScore']} نقطة",
            speech=f"مبروك يا {champion['name']}! كسبت الجيم!",
        )
    else:
        room["championName"] = None
        add_log(room, f"انتهت الجولة {room['round']} — جاهزين للجولة الجاية.")
    room["version"] += 1


def start_round(room):
    for p in room["players"]:
        room["discard"].extend(p["numbers"])
        room["discard"].extend(p["modifiers"])
        if p["secondChanceCard"]:
            room["discard"].append(p["secondChanceCard"])
        p["numbers"] = []
        p["modifiers"] = []
        p["hasSecondChance"] = False
        p["secondChanceCard"] = None
        p["status"] = "active"
        p["lastCardId"] = None

    room["phase"] = "dealing"
    room["pendingAction"] = None
    room["queuedActions"] = []
    room["lastRoundSummary"] = None
    n = len(room["players"])
    room["dealQueue"] = [(room["dealerIndex"] + i) % n for i in range(n)]
    add_log(room, f"--- بداية الجولة {room['round']} (الموزع: {room['players'][room['dealerIndex']]['name']}) ---")
    continue_flow(room)


def apply_drawn_card(room, player, card, silent_deal=False):
    player["lastCardId"] = card["id"]

    if card["type"] == "number":
        num_word = ARABIC_NUMS.get(card["value"], str(card["value"]))
        dup = any(c["value"] == card["value"] for c in player["numbers"])
        if dup:
            if player["hasSecondChance"]:
                room["discard"].append(card)
                if player["secondChanceCard"]:
                    room["discard"].append(player["secondChanceCard"])
                player["hasSecondChance"] = False
                player["secondChanceCard"] = None
                add_log(room, f"❤️ {player['name']} سحب {card['value']} متكرر لكن الفرصة التانية أنقذته!")
                push_event(
                    room,
                    "rescue",
                    cardKey="act_second_chance",
                    audioKey="ev_rescue",
                    callName=player["name"],
                    dupKey=card["key"],
                    title=f"فرصة تانية أنقذت {player['name']}!",
                    subtitle=f"اترمى كارت {card['value']} المتكرر وكمل الجولة",
                    speech=f"فرصة تانية أنقذت {player['name']}!",
                )
            else:
                room["discard"].append(card)
                player["status"] = "busted"
                add_log(room, f"💥 {player['name']} سحب {card['value']} متكرر واتحرق! (0 نقطة)")
                push_event(
                    room,
                    "bust",
                    cardKey=card["key"],
                    audioKey="ev_bust",
                    callName=player["name"],
                    title=f"{player['name']} اتحرق!",
                    subtitle=f"سحب رقم {card['value']} متكرر وخرج بصفر نقطة",
                    speech=f"{player['name']} اتحرق!",
                )
        else:
            player["numbers"].append(card)
            player["numbers"].sort(key=lambda c: c["value"])
            add_log(room, f"{player['name']} سحب رقم {card['value']}.")
            if len(player["numbers"]) >= 7:
                player["status"] = "flip7"
                add_log(room, f"🔥 {player['name']} عمل 7MOMEN! (+15 بونص ونهاية الجولة فوراً)")
                push_event(
                    room,
                    "flip7",
                    cardKey=card["key"],
                    audioKey="ev_flip7",
                    callName=player["name"],
                    title=f"7MOMEN! {player['name']} قفّل الجولة!",
                    subtitle="جمع 7 أرقام مختلفة وكسب +15 نقطة بونص",
                    speech=f"سيفن مؤمن! {player['name']} قفّل الجولة!",
                )
            elif not silent_deal:
                push_event(
                    room,
                    "number",
                    cardKey=card["key"],
                    audioKey=card["key"],
                    cardValue=card["value"],
                    title=f"رقم {card['value']}",
                    subtitle=f"{player['name']} سحب كارت {card['value']}",
                    speech=f"{num_word}",
                )
        return False

    if card["type"] == "modifier":
        player["modifiers"].append(card)
        add_log(room, f"✨ {player['name']} سحب كارت تعديل {card['label']}!")
        if card["modType"] == "x2":
            speech = "دابل إكس اتنين!"
            title = "دابل ×2!"
        else:
            val_word = ARABIC_NUMS.get(card["value"], str(card["value"]))
            speech = f"بونص زائد {val_word}!"
            title = f"بونص {card['label']}!"
        if not silent_deal:
            push_event(
                room,
                "modifier",
                cardKey=card["key"],
                audioKey=card["key"].replace("+", "plus"),
                modType=card["modType"],
                title=title,
                subtitle=f"{player['name']} سحب {card['label']}",
                speech=speech,
            )
        return False

    if card["type"] == "action":
        atype = card["actionType"]
        if atype == "second_chance":
            if not player["hasSecondChance"]:
                player["hasSecondChance"] = True
                player["secondChanceCard"] = card
                add_log(room, f"❤️ {player['name']} حصل على كارت فرصة تانية.")
                push_event(
                    room,
                    "second_chance",
                    cardKey="act_second_chance",
                    audioKey="act_second_chance",
                    title="فرصة تانية!",
                    subtitle=f"{player['name']} معاه قلب الحماية",
                    speech="فرصة تانية!",
                )
                return False
            eligible = [p for p in active_players(room) if p["id"] != player["id"] and not p["hasSecondChance"]]
            if not eligible:
                room["discard"].append(card)
                add_log(room, "❤️ كارت فرصة تانية إضافي اترمى لعدم وجود لاعب متاح.")
                return False
            if len(eligible) == 1:
                t = eligible[0]
                t["hasSecondChance"] = True
                t["secondChanceCard"] = card
                add_log(room, f"❤️ {player['name']} ادّى فرصة تانية لـ {t['name']}.")
                push_event(
                    room,
                    "second_chance",
                    cardKey="act_second_chance",
                    audioKey="act_second_chance",
                    callName=t["name"],
                    title=f"فرصة تانية لـ {t['name']}!",
                    subtitle=f"{player['name']} ادّاله كارت القلب",
                    speech=f"فرصة تانية لـ {t['name']}!",
                )
                return False
            room["pendingAction"] = {
                "actorId": player["id"],
                "card": card,
                "eligibleIds": [p["id"] for p in eligible],
                "desc": f"{player['name']} معاه فرصة تانية بالفعل — اختار لاعب تديله الكارت:",
            }
            return True

        if atype in ("freeze", "flip_three"):
            eligible = active_players(room)
            if not eligible:
                room["discard"].append(card)
                return False
            if len(eligible) == 1:
                execute_targeted_action(room, player, card, eligible[0])
                return False
            desc = (
                f"{player['name']} سحب كارت تجميد (Freeze)! اختار لاعب يتجمّد ويحتفظ بنقطه:"
                if atype == "freeze"
                else f"{player['name']} سحب كارت 3 سيوف (Flip Three)! اختار لاعب يسحب 3 كروت ورا بعض:"
            )
            push_event(
                room,
                "power_drawn",
                cardKey=card["key"],
                audioKey=card["key"],
                actionType=atype,
                title="كارت تجميد!" if atype == "freeze" else "تلات سيوف!",
                subtitle=f"{player['name']} بيختار الضحية...",
                speech="كارت تجميد!" if atype == "freeze" else "تلات سيوف!",
            )
            room["pendingAction"] = {
                "actorId": player["id"],
                "card": card,
                "eligibleIds": [p["id"] for p in eligible],
                "desc": desc,
            }
            return True
    return False


def execute_targeted_action(room, actor, card, target):
    atype = card["actionType"]
    if atype == "second_chance":
        target["hasSecondChance"] = True
        target["secondChanceCard"] = card
        add_log(room, f"❤️ {actor['name']} ادّى كارت الفرصة التانية لـ {target['name']}.")
        push_event(
            room,
            "second_chance",
            cardKey="act_second_chance",
            audioKey="act_second_chance",
            callName=target["name"],
            title=f"فرصة تانية لـ {target['name']}!",
            subtitle=f"{actor['name']} ادّاله كارت القلب",
            speech=f"فرصة تانية لـ {target['name']}!",
        )
        return

    if atype == "freeze":
        room["discard"].append(card)
        target["status"] = "frozen"
        pts = calc_round_score(target)["total"]
        add_log(room, f"❄️ {actor['name']} جمّد {target['name']} (خرج بـ {pts} نقطة).")
        push_event(
            room,
            "freeze",
            cardKey="act_freeze",
            audioKey="ev_freeze",
            callName=target["name"],
            title=f"{target['name']} اتجمّد!",
            subtitle=f"خرج من الجولة بـ {pts} نقطة",
            speech=f"{target['name']} اتجمّد!",
        )
        return

    if atype == "flip_three":
        room["discard"].append(card)
        add_log(room, f"⚔️ {actor['name']} لعب Flip Three على {target['name']}!")
        push_event(
            room,
            "flip_three",
            cardKey="act_flip_three",
            audioKey="act_flip_three",
            callName=target["name"],
            title=f"تلات سيوف على {target['name']}!",
            subtitle="مجبر يسحب 3 كروت ورا بعض!",
            speech=f"تلات سيوف على {target['name']}!",
        )
        queued = []
        for _ in range(3):
            if target["status"] != "active":
                break
            c = draw_card(room)
            if not c:
                break
            if c["type"] == "action" and c["actionType"] in ("freeze", "flip_three"):
                queued.append((target["id"], c))
                add_log(room, f"⏳ طلع كارت {c['label']} لـ {target['name']} أثناء Flip Three (هيتنفذ بعد التلات كروت).")
                continue
            paused = apply_drawn_card(room, target, c, silent_deal=False)
            if paused:
                room["queuedActions"].extend(queued)
                return
            if target["status"] == "flip7":
                return
        room["queuedActions"].extend(queued)


def continue_flow(room):
    while True:
        if room["pendingAction"]:
            room["version"] += 1
            schedule_bot_if_needed(room)
            return

        if is_round_over(room):
            finish_round(room)
            return

        if room["queuedActions"]:
            actor_id, act_card = room["queuedActions"].pop(0)
            actor = next((p for p in room["players"] if p["id"] == actor_id), room["players"][0])
            paused = apply_drawn_card(room, actor, act_card, silent_deal=False)
            if paused:
                room["version"] += 1
                schedule_bot_if_needed(room)
                return
            continue

        if room["phase"] == "dealing":
            if room["dealQueue"]:
                idx = room["dealQueue"].pop(0)
                player = room["players"][idx]
                if player["status"] != "active":
                    continue
                room["currentPlayerIndex"] = idx
                card = draw_card(room)
                if not card:
                    finish_round(room)
                    return
                paused = apply_drawn_card(room, player, card, silent_deal=True)
                if paused:
                    room["version"] += 1
                    schedule_bot_if_needed(room)
                    return
                continue
            else:
                room["phase"] = "playing"
                room["currentPlayerIndex"] = find_next_active(room, room["dealerIndex"] - 1)
                if room["currentPlayerIndex"] == -1:
                    finish_round(room)
                    return
                curr = room["players"][room["currentPlayerIndex"]]
                room["liveMessage"] = f"دور {curr['name']}: اسحب كارت (Hit) أو اقف (Stay)."
                room["version"] += 1
                schedule_bot_if_needed(room)
                return

        if room["phase"] == "playing":
            curr = room["players"][room["currentPlayerIndex"]]
            if curr["status"] != "active":
                nxt = find_next_active(room, room["currentPlayerIndex"])
                if nxt == -1:
                    finish_round(room)
                    return
                room["currentPlayerIndex"] = nxt
                curr = room["players"][nxt]
            room["liveMessage"] = f"دور {curr['name']}: اسحب كارت (Hit) أو اقف (Stay)."
            room["version"] += 1
            schedule_bot_if_needed(room)
            return
        return


def schedule_bot_if_needed(room):
    code = room["code"]
    if room["pendingAction"]:
        actor = next((p for p in room["players"] if p["id"] == room["pendingAction"]["actorId"]), None)
        if actor and actor["isBot"]:
            threading.Timer(1.3, run_bot_step, args=(code,)).start()
    elif room["phase"] == "playing":
        curr = room["players"][room["currentPlayerIndex"]]
        if curr["isBot"] and curr["status"] == "active":
            threading.Timer(1.5, run_bot_step, args=(code,)).start()


def run_bot_step(room_code):
    with ROOMS_LOCK:
        room = ROOMS.get(room_code)
        if not room:
            return
        if room["pendingAction"]:
            pa = room["pendingAction"]
            actor = next((p for p in room["players"] if p["id"] == pa["actorId"]), None)
            if not actor or not actor["isBot"]:
                return
            eligible = [p for p in room["players"] if p["id"] in pa["eligibleIds"]]
            others = [p for p in eligible if p["id"] != actor["id"]]
            atype = pa["card"]["actionType"]
            if atype == "second_chance":
                target = min(others or eligible, key=lambda p: p["totalScore"])
            elif atype == "freeze":
                target = max(others or eligible, key=lambda p: p["totalScore"] + calc_round_score(p)["total"])
            else:
                target = max(others or eligible, key=lambda p: len(p["numbers"]))
            room["pendingAction"] = None
            execute_targeted_action(room, actor, pa["card"], target)
            if room["phase"] == "playing" and not room["pendingAction"] and not room["queuedActions"]:
                room["currentPlayerIndex"] = find_next_active(room, room["currentPlayerIndex"])
            continue_flow(room)
            return

        if room["phase"] == "playing":
            bot = room["players"][room["currentPlayerIndex"]]
            if not bot["isBot"] or bot["status"] != "active":
                return
            sc = calc_round_score(bot)["total"]
            owned = {c["value"] for c in bot["numbers"]}
            pool = room["deck"] or room["discard"]
            risk = 0 if (bot["hasSecondChance"] or not pool or not owned) else round(
                100 * sum(1 for c in pool if c["type"] == "number" and c["value"] in owned) / len(pool)
            )
            should_hit = True
            if not bot["hasSecondChance"]:
                if (sc >= 28 and risk >= 24) or (sc >= 20 and risk >= 32) or (bot["totalScore"] + sc >= room["targetScore"] and sc >= 15):
                    should_hit = False
            if should_hit:
                card = draw_card(room)
                if not card:
                    finish_round(room)
                    return
                paused = apply_drawn_card(room, bot, card, silent_deal=False)
                if not paused and not is_round_over(room):
                    room["currentPlayerIndex"] = find_next_active(room, room["currentPlayerIndex"])
                continue_flow(room)
            else:
                bot["status"] = "stayed"
                add_log(room, f"{bot['name']} وقف وضمّن {sc} نقطة.")
                if is_round_over(room):
                    finish_round(room)
                else:
                    room["currentPlayerIndex"] = find_next_active(room, room["currentPlayerIndex"])
                    continue_flow(room)



def cleanup_voice_peers(room):
    now = time.time()
    vp = room.setdefault("voicePeers", {})
    stale = [pid for pid, info in vp.items() if now - info.get("lastSeen", 0) > 15]
    changed = False
    for pid in stale:
        vp.pop(pid, None)
        changed = True
    # Also prune old WebRTC signals (> 45s)
    sigs = room.setdefault("rtcSignals", [])
    if sigs:
        fresh = [s for s in sigs if now - s.get("ts", 0) <= 45]
        if len(fresh) != len(sigs):
            room["rtcSignals"] = fresh[-150:]
    if changed:
        room["version"] += 1
    return vp

def serialize_room(room):
    players_out = []
    for p in room["players"]:
        sc = calc_round_score(p)
        owned = {c["value"] for c in p["numbers"]}
        pool = room["deck"] or room["discard"]
        risk = 0 if (p["hasSecondChance"] or not pool or not owned) else round(
            100 * sum(1 for c in pool if c["type"] == "number" and c["value"] in owned) / len(pool)
        )
        players_out.append({
            "id": p["id"],
            "name": p["name"],
            "isBot": p["isBot"],
            "isHost": p["id"] == room["hostId"],
            "totalScore": p["totalScore"],
            "numbers": p["numbers"],
            "modifiers": p["modifiers"],
            "hasSecondChance": p["hasSecondChance"],
            "secondChanceCard": p["secondChanceCard"],
            "status": p["status"],
            "lastCardId": p["lastCardId"],
            "roundScore": sc,
            "bustRisk": risk,
        })
    return {
        "code": room["code"],
        "roomName": room["roomName"],
        "hostId": room["hostId"],
        "targetScore": room["targetScore"],
        "maxPlayers": room["maxPlayers"],
        "phase": room["phase"],
        "round": room["round"],
        "dealerIndex": room["dealerIndex"],
        "currentPlayerIndex": room["currentPlayerIndex"],
        "deckCount": len(room["deck"]),
        "discardCount": len(room["discard"]),
        "players": players_out,
        "pendingAction": room["pendingAction"],
        "logs": room["logs"],
        "events": room["events"],
        "chat": room.get("chat", []),
        "voicePeers": [
            {"id": pid, "name": info.get("name", ""), "muted": bool(info.get("muted", False))}
            for pid, info in cleanup_voice_peers(room).items()
        ],
        "liveMessage": room["liveMessage"],
        "lastRoundSummary": room["lastRoundSummary"],
        "championName": room.get("championName"),
        "version": room["version"],
        "lanUrl": f"http://{get_lan_ip()}:{PORT}",
    }


class Flip7Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        parsed = urlparse(self.path)
        client_ip = (self.headers.get("X-Forwarded-For") or self.client_address[0] or "unknown").split(",")[0].strip()
        if parsed.path in ("/", "/index.html"):
            with ROOMS_LOCK:
                STATS["totalVisits"] += 1
                STATS["activeSessions"][client_ip] = time.time()
                log_activity("👀", f"زيارة جديدة للموقع ({client_ip})")
            with open(INDEX_PATH, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if parsed.path.startswith("/audio/"):
            fname = os.path.basename(unquote(parsed.path))
            fpath = os.path.join(AUDIO_DIR, fname)
            if os.path.isfile(fpath) and fname.endswith(".mp3"):
                with open(fpath, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_json({"error": "Audio not found"}, 404)
            return

        if parsed.path == "/admin":
            qs = parse_qs(parsed.query)
            key = (qs.get("key", [""])[0]).strip()
            if key != ADMIN_KEY:
                html_403 = "<html dir='rtl'><body style='background:#07191b;color:#fb7185;font-family:sans-serif;text-align:center;padding:50px;'><h2>🔒 كلمة السر غير صحيحة</h2></body></html>".encode("utf-8")
                self.send_response(403)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_403)))
                self.end_headers()
                self.wfile.write(html_403)
                return
            html_bytes = render_admin_html(key).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(html_bytes)
            return

        if parsed.path == "/api/admin/stats":
            qs = parse_qs(parsed.query)
            key = (qs.get("key", [""])[0]).strip()
            if key != ADMIN_KEY:
                self.send_json({"error": "Unauthorized"}, 403)
                return
            now = time.time()
            with ROOMS_LOCK:
                STATS["activeSessions"] = {ip: ts for ip, ts in STATS["activeSessions"].items() if now - ts <= 30}
                active_rooms = []
                in_rooms_count = 0
                for r in ROOMS.values():
                    in_rooms_count += sum(1 for p in r["players"] if not p["isBot"])
                    active_rooms.append({
                        "code": r["code"],
                        "roomName": r["roomName"],
                        "phase": r["phase"],
                        "round": r["round"],
                        "players": [{"name": p["name"], "totalScore": p["totalScore"]} for p in r["players"]],
                    })
                payload = {
                    "startedAt": SERVER_STARTED_AT,
                    "onlineNow": max(len(STATS["activeSessions"]), in_rooms_count),
                    "totalVisits": STATS["totalVisits"],
                    "totalRoomsCreated": STATS["totalRoomsCreated"],
                    "totalGamesStarted": STATS["totalGamesStarted"],
                    "activeRooms": active_rooms,
                    "activity": STATS["activity"],
                }
            self.send_json(payload)
            return

        if parsed.path == "/api/health":
            self.send_json({"ok": True, "rooms": len(ROOMS)})
            return

        if parsed.path == "/api/info":
            host_hdr = self.headers.get("Host", "")
            proto = self.headers.get("X-Forwarded-Proto", "http")
            if host_hdr and not host_hdr.startswith(("127.0.0.1", "localhost")):
                url = f"{proto}://{host_hdr}"
            else:
                url = f"http://{get_lan_ip()}:{PORT}"
            self.send_json({"lanUrl": url, "port": PORT})
            return

        if parsed.path == "/api/voice/chunks":
            qs = parse_qs(parsed.query)
            code = (qs.get("code", [""])[0] or "").strip().upper()
            pid = (qs.get("playerId", [""])[0] or "").strip()
            try:
                since = int(qs.get("since", ["0"])[0])
            except Exception:
                since = 0
            with ROOMS_LOCK:
                room = ROOMS.get(code)
                if not room:
                    self.send_json({"error": "الروم مش موجودة."}, 404)
                    return
                if not any(p["id"] == pid for p in room.get("players", [])):
                    self.send_json({"error": "غير مصرح لك بالوصول لصوت هذه الروم."}, 403)
                    return
                vp = cleanup_voice_peers(room)
                if pid in vp:
                    vp[pid]["lastSeen"] = time.time()
                now = time.time()
                # Prune audio chunks older than 6 seconds
                chunks = [c for c in room.get("voiceChunks", []) if now - c["ts"] <= 6.0]
                room["voiceChunks"] = chunks[-80:]
                out_chunks = [
                    {
                        "id": c["id"],
                        "from": c["from"],
                        "name": c["name"],
                        "sr": c["sr"],
                        "pcm": c["pcm"],
                    }
                    for c in chunks
                    if c["id"] > since and c["from"] != pid
                ]
                latest_id = chunks[-1]["id"] if chunks else since
                peers_out = [
                    {"id": p_id, "name": info.get("name", ""), "muted": bool(info.get("muted", False))}
                    for p_id, info in vp.items()
                ]
                self.send_json({"chunks": out_chunks, "latestId": latest_id, "voicePeers": peers_out})
            return

        if parsed.path == "/api/state":
            qs = parse_qs(parsed.query)
            code = (qs.get("room", [""])[0]).strip().upper()
            pid = (qs.get("player", [""])[0]).strip()
            with ROOMS_LOCK:
                STATS["activeSessions"][client_ip] = time.time()
                room = ROOMS.get(code)
                if not room:
                    self.send_json({"closed": True})
                    return
                if pid and not any(p["id"] == pid for p in room["players"]):
                    self.send_json({"kicked": True})
                    return
                self.send_json(serialize_room(room))
            return

        self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            body = self.read_json()
        except Exception:
            self.send_json({"error": "Invalid JSON"}, 400)
            return

        with ROOMS_LOCK:
            if parsed.path == "/api/create":
                player_name = (body.get("playerName") or "المضيف").strip()[:18] or "المضيف"
                room_name = (body.get("roomName") or "سهرة 7MOMEN").strip()[:28] or "سهرة 7MOMEN"
                target_score = int(body.get("targetScore") or 200)
                max_players = max(2, min(18, int(body.get("maxPlayers") or 6)))

                code = str(random.randint(1000, 9999))
                while code in ROOMS:
                    code = str(random.randint(1000, 9999))

                host_id = "p1_" + secrets.token_hex(4)
                room = {
                    "code": code,
                    "roomName": room_name,
                    "hostId": host_id,
                    "targetScore": target_score,
                    "maxPlayers": max_players,
                    "phase": "waiting",
                    "round": 1,
                    "dealerIndex": 0,
                    "currentPlayerIndex": 0,
                    "deck": [],
                    "discard": [],
                    "players": [{
                        "id": host_id,
                        "name": player_name,
                        "isBot": False,
                        "totalScore": 0,
                        "numbers": [],
                        "modifiers": [],
                        "hasSecondChance": False,
                        "secondChanceCard": None,
                        "status": "active",
                        "lastCardId": None,
                    }],
                    "pendingAction": None,
                    "dealQueue": [],
                    "queuedActions": [],
                    "logs": [f"تم إنشاء الروم {code} بواسطة {player_name}."],
                    "events": [],
                    "nextEventId": 0,
                    "chat": [],
                    "nextChatId": 0,
                    "liveMessage": "في انتظار دخول صحابك للروم...",
                    "lastRoundSummary": None,
                    "championName": None,
                    "version": 1,
                    "nextPid": 2,
                }
                ROOMS[code] = room
                STATS["totalRoomsCreated"] += 1
                log_activity("🏠", f"{player_name} عمل روم جديدة ({room_name} — كود {code})")
                self.send_json({"playerId": host_id, "room": serialize_room(room)})
                return

            if parsed.path == "/api/join":
                code = str(body.get("roomCode") or "").strip().upper()
                player_name = (body.get("playerName") or "لاعب").strip()[:18] or "لاعب"
                room = ROOMS.get(code)
                if not room:
                    self.send_json({"error": "كود الروم غلط أو مش موجود."}, 404)
                    return
                if room["phase"] != "waiting":
                    self.send_json({"error": "الجيم بدأ بالفعل في الروم دي."}, 400)
                    return
                if len(room["players"]) >= room["maxPlayers"]:
                    self.send_json({"error": "الروم اكتملت بالعدد الأقصى للاعبين."}, 400)
                    return

                pid = f"p{room['nextPid']}_{secrets.token_hex(4)}"
                room["nextPid"] += 1
                room["players"].append({
                    "id": pid,
                    "name": player_name,
                    "isBot": False,
                    "totalScore": 0,
                    "numbers": [],
                    "modifiers": [],
                    "hasSecondChance": False,
                    "secondChanceCard": None,
                    "status": "active",
                    "lastCardId": None,
                })
                add_log(room, f"انضم {player_name} للروم.")
                log_activity("👤", f"{player_name} دخل روم {code}")
                room["version"] += 1
                self.send_json({"playerId": pid, "room": serialize_room(room)})
                return

            if parsed.path == "/api/add_bot":
                code = str(body.get("roomCode") or "").strip().upper()
                pid = body.get("playerId")
                room = ROOMS.get(code)
                if not room or room["hostId"] != pid or room["phase"] != "waiting":
                    self.send_json({"error": "غير مسموح."}, 403)
                    return
                if len(room["players"]) >= room["maxPlayers"]:
                    self.send_json({"error": "الروم ممتلئة."}, 400)
                    return
                bid = f"p{room['nextPid']}"
                room["nextPid"] += 1
                bot_num = sum(1 for p in room["players"] if p["isBot"]) + 1
                room["players"].append({
                    "id": bid,
                    "name": f"بوت {bot_num}",
                    "isBot": True,
                    "totalScore": 0,
                    "numbers": [],
                    "modifiers": [],
                    "hasSecondChance": False,
                    "secondChanceCard": None,
                    "status": "active",
                    "lastCardId": None,
                })
                room["version"] += 1
                self.send_json({"room": serialize_room(room)})
                return

            if parsed.path == "/api/kick":
                code = str(body.get("roomCode") or "").strip().upper()
                pid = body.get("playerId")
                target_id = body.get("targetId")
                room = ROOMS.get(code)
                if not room or room["hostId"] != pid:
                    self.send_json({"error": "المضيف بس اللي يقدر يشيل حد."}, 403)
                    return
                if target_id == room["hostId"]:
                    self.send_json({"error": "ماينفعش تشيل نفسك."}, 400)
                    return
                idx = next((i for i, p in enumerate(room["players"]) if p["id"] == target_id), -1)
                if idx == -1:
                    self.send_json({"error": "اللاعب مش موجود."}, 404)
                    return

                target = room["players"][idx]
                room["discard"].extend(target["numbers"])
                room["discard"].extend(target["modifiers"])
                if target["secondChanceCard"]:
                    room["discard"].append(target["secondChanceCard"])
                if room["pendingAction"] and room["pendingAction"]["actorId"] == target_id:
                    room["pendingAction"] = None
                room["queuedActions"] = [qa for qa in room["queuedActions"] if qa[0] != target_id]

                was_current = (idx == room["currentPlayerIndex"])
                room["players"].pop(idx)
                add_log(room, f"🚫 تم إزالة {target['name']} من الروم بواسطة المضيف.")

                if room["players"]:
                    if room["dealerIndex"] >= len(room["players"]):
                        room["dealerIndex"] = 0
                    elif idx < room["dealerIndex"]:
                        room["dealerIndex"] -= 1

                    if room["phase"] != "waiting":
                        if idx < room["currentPlayerIndex"]:
                            room["currentPlayerIndex"] -= 1
                        if room["currentPlayerIndex"] >= len(room["players"]):
                            room["currentPlayerIndex"] = 0
                        if len(room["players"]) < 2 and room["phase"] == "playing":
                            finish_round(room)
                        elif was_current and room["phase"] == "playing":
                            if is_round_over(room):
                                finish_round(room)
                            else:
                                nxt = find_next_active(room, room["currentPlayerIndex"] - 1)
                                if nxt == -1:
                                    finish_round(room)
                                else:
                                    room["currentPlayerIndex"] = nxt
                                    continue_flow(room)
                        elif room["phase"] == "playing" and is_round_over(room):
                            finish_round(room)

                room["version"] += 1
                self.send_json({"room": serialize_room(room)})
                return

            if parsed.path == "/api/close_room":
                code = str(body.get("roomCode") or "").strip().upper()
                pid = body.get("playerId")
                room = ROOMS.get(code)
                if not room or room["hostId"] != pid:
                    self.send_json({"error": "المضيف بس اللي يقدر يقفل الروم."}, 403)
                    return
                del ROOMS[code]
                self.send_json({"closed": True})
                return

            if parsed.path == "/api/leave":
                code = str(body.get("roomCode") or "").strip().upper()
                pid = body.get("playerId")
                room = ROOMS.get(code)
                if not room:
                    self.send_json({"left": True})
                    return
                if room["hostId"] == pid:
                    del ROOMS[code]
                    self.send_json({"left": True, "closed": True})
                    return
                idx = next((i for i, p in enumerate(room["players"]) if p["id"] == pid), -1)
                if idx != -1:
                    target = room["players"][idx]
                    room["discard"].extend(target["numbers"])
                    room["discard"].extend(target["modifiers"])
                    if target["secondChanceCard"]:
                        room["discard"].append(target["secondChanceCard"])
                    if room["pendingAction"] and room["pendingAction"]["actorId"] == pid:
                        room["pendingAction"] = None
                    room["queuedActions"] = [qa for qa in room["queuedActions"] if qa[0] != pid]
                    was_current = (idx == room["currentPlayerIndex"])
                    room["players"].pop(idx)
                    add_log(room, f"🚪 {target['name']} غادر الروم.")
                    if room["players"]:
                        if room["dealerIndex"] >= len(room["players"]):
                            room["dealerIndex"] = 0
                        elif idx < room["dealerIndex"]:
                            room["dealerIndex"] -= 1
                        if room["phase"] != "waiting":
                            if idx < room["currentPlayerIndex"]:
                                room["currentPlayerIndex"] -= 1
                            if room["currentPlayerIndex"] >= len(room["players"]):
                                room["currentPlayerIndex"] = 0
                            if len(room["players"]) < 2 and room["phase"] == "playing":
                                finish_round(room)
                            elif was_current and room["phase"] == "playing":
                                if is_round_over(room):
                                    finish_round(room)
                                else:
                                    nxt = find_next_active(room, room["currentPlayerIndex"] - 1)
                                    if nxt == -1:
                                        finish_round(room)
                                    else:
                                        room["currentPlayerIndex"] = nxt
                                        continue_flow(room)
                            elif room["phase"] == "playing" and is_round_over(room):
                                finish_round(room)
                    room["version"] += 1
                self.send_json({"left": True})
                return

            if parsed.path == "/api/chat":
                code = str(body.get("roomCode") or "").strip().upper()
                pid = body.get("playerId")
                text = str(body.get("text") or "").strip()[:240]
                reply_to_id = body.get("replyToId")
                room = ROOMS.get(code)
                if not room:
                    self.send_json({"error": "الروم مش موجودة."}, 404)
                    return
                sender = next((p for p in room["players"] if p["id"] == pid), None)
                if not sender or not text:
                    self.send_json({"error": "رسالة غير صالحة."}, 400)
                    return
                reply_obj = None
                if reply_to_id is not None:
                    try:
                        rid = int(reply_to_id)
                        orig = next((m for m in room.get("chat", []) if m.get("id") == rid), None)
                        if orig:
                            reply_obj = {
                                "id": orig["id"],
                                "senderName": orig["senderName"],
                                "text": str(orig["text"])[:90],
                            }
                    except Exception:
                        reply_obj = None
                room["nextChatId"] = room.get("nextChatId", 0) + 1
                msg = {
                    "id": room["nextChatId"],
                    "senderId": sender["id"],
                    "senderName": sender["name"],
                    "text": text,
                    "time": datetime.now(CAIRO_TZ).strftime("%I:%M %p"),
                    "replyTo": reply_obj,
                    "reactions": {},
                }
                room.setdefault("chat", []).append(msg)
                if len(room["chat"]) > 80:
                    room["chat"] = room["chat"][-80:]
                room["version"] += 1
                self.send_json({"room": serialize_room(room)})
                return

            if parsed.path == "/api/chat_react":
                code = str(body.get("roomCode") or "").strip().upper()
                pid = body.get("playerId")
                msg_id = body.get("messageId")
                emoji = str(body.get("emoji") or "").strip()[:8]
                room = ROOMS.get(code)
                if not room:
                    self.send_json({"error": "الروم مش موجودة."}, 404)
                    return
                sender = next((p for p in room["players"] if p["id"] == pid), None)
                if not sender or not emoji:
                    self.send_json({"error": "بيانات غير صالحة."}, 400)
                    return
                try:
                    mid = int(msg_id)
                except Exception:
                    self.send_json({"error": "رسالة غير صالحة."}, 400)
                    return
                target_msg = next((m for m in room.get("chat", []) if m.get("id") == mid), None)
                if not target_msg:
                    self.send_json({"error": "الرسالة غير موجودة."}, 404)
                    return
                reacts = target_msg.setdefault("reactions", {})
                users = reacts.setdefault(emoji, [])
                if pid in users:
                    users.remove(pid)
                    if not users:
                        reacts.pop(emoji, None)
                else:
                    users.append(pid)
                room["version"] += 1
                self.send_json({"room": serialize_room(room)})
                return

            if parsed.path == "/api/voice/join":
                code = str(body.get("roomCode") or "").strip().upper()
                pid = body.get("playerId")
                muted = bool(body.get("muted", False))
                room = ROOMS.get(code)
                if not room:
                    self.send_json({"error": "الروم مش موجودة."}, 404)
                    return
                player = next((p for p in room["players"] if p["id"] == pid), None)
                if not player:
                    self.send_json({"error": "اللاعب غير موجود في الروم."}, 400)
                    return
                vp = cleanup_voice_peers(room)
                prev = vp.get(pid)
                vp[pid] = {
                    "name": player["name"],
                    "muted": muted,
                    "lastSeen": time.time(),
                }
                if prev is None or prev.get("muted") != muted:
                    room["version"] += 1
                peers_out = [
                    {"id": p_id, "name": info.get("name", ""), "muted": bool(info.get("muted", False))}
                    for p_id, info in vp.items()
                ]
                self.send_json({"ok": True, "voicePeers": peers_out, "room": serialize_room(room)})
                return

            if parsed.path == "/api/voice/leave":
                code = str(body.get("roomCode") or "").strip().upper()
                pid = body.get("playerId")
                room = ROOMS.get(code)
                if not room:
                    self.send_json({"ok": True})
                    return
                vp = room.setdefault("voicePeers", {})
                if pid in vp:
                    vp.pop(pid, None)
                    room["rtcSignals"] = [
                        s for s in room.get("rtcSignals", [])
                        if s.get("from") != pid and s.get("to") != pid
                    ]
                    room["version"] += 1
                self.send_json({"ok": True, "room": serialize_room(room)})
                return

            if parsed.path == "/api/voice/chunk":
                code = str(body.get("roomCode") or "").strip().upper()
                pid = body.get("playerId")
                pcm = str(body.get("pcm") or "")
                sr = int(body.get("sr") or 8000)
                room = ROOMS.get(code)
                if not room:
                    self.send_json({"error": "الروم مش موجودة."}, 404)
                    return
                sender = next((p for p in room.get("players", []) if p["id"] == pid), None)
                if not sender:
                    self.send_json({"error": "غير مصرح بإرسال الصوت خارج الروم."}, 403)
                    return
                if not pcm or len(pcm) > 48000:
                    self.send_json({"error": "بيانات صوت غير صالحة."}, 400)
                    return
                vp = cleanup_voice_peers(room)
                if pid in vp:
                    vp[pid]["lastSeen"] = time.time()
                room["nextVoiceChunkId"] = room.get("nextVoiceChunkId", 0) + 1
                now = time.time()
                chunks = [c for c in room.get("voiceChunks", []) if now - c["ts"] <= 6.0]
                chunks.append({
                    "id": room["nextVoiceChunkId"],
                    "from": pid,
                    "name": sender["name"],
                    "sr": max(6000, min(16000, sr)),
                    "pcm": pcm,
                    "ts": now,
                })
                room["voiceChunks"] = chunks[-80:]
                self.send_json({"ok": True, "id": room["nextVoiceChunkId"]})
                return

            if parsed.path == "/api/start":
                code = str(body.get("roomCode") or "").strip().upper()
                pid = body.get("playerId")
                room = ROOMS.get(code)
                if not room or room["hostId"] != pid:
                    self.send_json({"error": "المضيف بس اللي يقدر يبدأ الجيم."}, 403)
                    return
                if len(room["players"]) < 2:
                    self.send_json({"error": "لازم على الأقل لاعبين عشان تبدأوا."}, 400)
                    return
                room["deck"] = create_official_deck()
                room["discard"] = []
                room["round"] = 1
                room["dealerIndex"] = 0
                for p in room["players"]:
                    p["totalScore"] = 0
                STATS["totalGamesStarted"] += 1
                log_activity("🃏", f"بدأ جيم في روم {code} ({len(room['players'])} لاعبين)")
                start_round(room)
                self.send_json({"room": serialize_room(room)})
                return

            if parsed.path == "/api/action":
                code = str(body.get("roomCode") or "").strip().upper()
                pid = body.get("playerId")
                act = body.get("action")
                room = ROOMS.get(code)
                if not room:
                    self.send_json({"error": "الروم مش موجودة."}, 404)
                    return

                if act == "next_round":
                    if room["hostId"] != pid or room["phase"] != "round_end":
                        self.send_json({"error": "المضيف بس اللي يقدر يبدأ الجولة الجاية."}, 403)
                        return
                    room["round"] += 1
                    room["dealerIndex"] = (room["dealerIndex"] + 1) % len(room["players"])
                    start_round(room)
                    self.send_json({"room": serialize_room(room)})
                    return

                if act == "rematch":
                    if room["hostId"] != pid or room["phase"] != "game_over":
                        self.send_json({"error": "المضيف بس اللي يقدر يبدأ جيم جديد."}, 403)
                        return
                    room["deck"] = create_official_deck()
                    room["discard"] = []
                    room["round"] = 1
                    room["dealerIndex"] = 0
                    for p in room["players"]:
                        p["totalScore"] = 0
                    start_round(room)
                    self.send_json({"room": serialize_room(room)})
                    return

                if act == "choose_target":
                    pa = room["pendingAction"]
                    if not pa or pa["actorId"] != pid:
                        self.send_json({"error": "مش دورك تختار."}, 403)
                        return
                    target_id = body.get("targetId")
                    if target_id not in pa["eligibleIds"]:
                        self.send_json({"error": "لاعب غير متاح."}, 400)
                        return
                    actor = next(p for p in room["players"] if p["id"] == pid)
                    target = next(p for p in room["players"] if p["id"] == target_id)
                    room["pendingAction"] = None
                    execute_targeted_action(room, actor, pa["card"], target)
                    if room["phase"] == "playing" and not room["pendingAction"] and not room["queuedActions"] and not is_round_over(room):
                        room["currentPlayerIndex"] = find_next_active(room, room["currentPlayerIndex"])
                    continue_flow(room)
                    self.send_json({"room": serialize_room(room)})
                    return

                if room["phase"] != "playing" or room["pendingAction"]:
                    self.send_json({"error": "استنى شوية، فيه حركة بتتنفذ."}, 400)
                    return

                curr = room["players"][room["currentPlayerIndex"]]
                if curr["id"] != pid:
                    self.send_json({"error": "مش دورك دلوقتي!"}, 403)
                    return

                if act == "hit":
                    card = draw_card(room)
                    if not card:
                        finish_round(room)
                    else:
                        paused = apply_drawn_card(room, curr, card, silent_deal=False)
                        if not paused and not is_round_over(room):
                            room["currentPlayerIndex"] = find_next_active(room, room["currentPlayerIndex"])
                        continue_flow(room)
                    self.send_json({"room": serialize_room(room)})
                    return

                if act == "stay":
                    sc = calc_round_score(curr)["total"]
                    curr["status"] = "stayed"
                    add_log(room, f"{curr['name']} وقف وضمّن {sc} نقطة.")
                    if is_round_over(room):
                        finish_round(room)
                    else:
                        room["currentPlayerIndex"] = find_next_active(room, room["currentPlayerIndex"])
                        continue_flow(room)
                    self.send_json({"room": serialize_room(room)})
                    return

                self.send_json({"error": "أمر غير معروف."}, 400)
                return

        self.send_json({"error": "Not found"}, 404)


def main():
    lan_ip = get_lan_ip()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Flip7Handler)
    print("=" * 56)
    print("  7MOMEN — Skrew Animations + Voice Announcer!")
    print("=" * 56)
    print(f"  Server URL: http://{lan_ip}:{PORT}")
    print("  Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
        server.server_close()


if __name__ == "__main__":
    main()
