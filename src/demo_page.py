"""
demo_page.py: builds docs/demo/index.html, a Teams-style demo page of the simulated fortnight.

Called by src/simulate_day.py (you don't run this file directly).

What the page is
----------------
ONE self-contained HTML file: its own styling (CSS) and a little JavaScript, with the 20 simulated
conversations stored inside it as data. It loads nothing from the internet (no libraries, fonts or
images), so it works offline and on GitHub Pages.

  - Top:    "Synthetic data" label and a KPI strip
  - Left:   the 20 conversations
  - Right:  the chat (user <-> Intake Agent), and "behind the scenes": the timeline (assignment,
            acknowledgement, dispatcher alert, team lead alert), the agent-to-agent messages and
            the ticket

It looks Teams-LIKE (layout and colours) but uses no real product name or logo: it is a mock.

Safety: the JavaScript inserts every message as plain text (textContent), never as HTML, so a chat
message can never break or inject into the page.
"""

import html
import json

from src import config

SYNTHETIC_LABEL = "Synthetic data - fictional company Acme Global Foods"


def _pct(part, whole):
    return f"{100 * part / whole:.0f}%" if whole else "n/a"


def _min_sec(seconds):
    seconds = round(seconds)
    return f"{seconds // 60} min {seconds % 60:02d} s"


def conversation_data(run):
    """Turn one simulated run into the plain data the page's JavaScript displays."""
    ping, ticket = run["ping"], run["ticket"] or {}
    user = ping["sender_name"]
    escalations = list(ticket.get("escalations", []))
    chat, agent_messages, timeline = [], [], []

    for m in run["timeline"]:
        time = m["time"].strftime("%H:%M:%S")
        if m["kind"] == "chat":
            chat.append({"side": "user" if m["from"] == user else "agent", "name": m["from"],
                         "time": time, "text": m["text"]})
            continue

        if m["kind"] == "agent":
            agent_messages.append({"time": time, "from": m["from"], "to": m["to"], "text": m["text"]})
            data = m["data"]
            if data.get("request") == "assign_ticket":
                timeline.append({"time": time, "type": "ticket",
                                 "title": f"Ticket {ticket['number']} created ({ticket['priority']}, "
                                          f"{ticket['assignment_group']}) and sent to the Roster Agent"})
            elif data.get("status") == "assigned":
                title = (f"Assigned to {data['engineer']['name']} "
                         f"({data['shift_name']} shift of {data['shift_date']:%d %b})")
                if data.get("in_handover"):
                    title += ", handover window, so the incoming shift"
                timeline.append({"time": time, "type": "assign", "title": title, "detail": data.get("reason", "")})
            else:
                timeline.append({"time": time, "type": "human", "title": m["text"]})
        elif m["kind"] == "ack":
            timeline.append({"time": time, "type": "ack", "title": f"{m['from']} acknowledged: In progress"})
        elif m["kind"] == "alert" and m["from"] == "Fallback Agent" and escalations:
            e = escalations.pop(0)
            if e["level"] == "Dispatcher":
                title = f"No acknowledgement after {config.ACK_TIMEOUT_MINUTES} min: dispatcher {e['name']} alerted"
                kind = "dispatcher"
            else:
                total = config.ACK_TIMEOUT_MINUTES + config.TEAM_LEAD_EXTRA_MINUTES
                title = f"Still no acknowledgement after {total} min: shift team lead {e['name']} alerted"
                kind = "lead"
            timeline.append({"time": time, "type": kind, "title": title, "detail": m["text"]})
        elif m["kind"] == "alert":
            timeline.append({"time": time, "type": "notify",
                             "title": f"{m['to']} notified and asked to acknowledge"})

    escalated = bool(ticket.get("escalations"))
    return {
        "id": ping["ping_id"],
        "user": user,
        "site": ping["site_country"],
        "sent": ping["sent_at_ist"],
        "day": run["sent_at"].strftime("%a %d %b %Y"),
        "scenario": ping["scenario"].replace("_", " "),
        "preview": ping["message"],
        "priority": ticket.get("priority", "-"),
        "outcome": "escalated" if escalated else "ok",
        "chat": chat,
        "agents": agent_messages,
        "timeline": timeline,
        "ticket": {
            "Number": ticket.get("number", "-"),
            "State": ticket.get("state", "-"),
            "Priority": ticket.get("priority", "-"),
            "Impact": ticket.get("impact", "-"),
            "Urgency": ticket.get("urgency", "-"),
            "Team": ticket.get("assignment_group", "-"),
            "Application": ticket.get("cmdb_ci", "-"),
            "Assigned to": ticket.get("assigned_to", "-"),
            "Shift": ticket.get("assigned_shift", "-"),
        },
        "notes": ticket.get("work_notes", []),
    }


def kpi_cards(kpis):
    """(label, big number, small print) for the KPI strip."""
    k = kpis
    n = k["n"]
    fast = sum(s < config.FIRST_RESPONSE_TARGET_SECONDS for s in k["first_replies"])
    slowest = max(k["first_replies"])
    cards = [
        ("First reply by the agent", f"{fast}/{n} under {config.FIRST_RESPONSE_TARGET_SECONDS} s",
         "slowest: under 1 second" if slowest < 1 else f"slowest: {slowest:.1f} s"),
        ("Auto-assigned", _pct(len(k["auto_assigned"]), n),
         f"{len(k['auto_assigned'])}/{n} to an on-shift engineer"),
        ("Escalated to dispatcher", _pct(len(k["to_dispatcher"]), n),
         f"{len(k['to_dispatcher'])}/{n}: no ack in {config.ACK_TIMEOUT_MINUTES} min"),
        ("Escalated to team lead", _pct(len(k["to_lead"]), n),
         f"{len(k['to_lead'])}/{n}: no ack after "
         f"{config.ACK_TIMEOUT_MINUTES + config.TEAM_LEAD_EXTRA_MINUTES} min"),
        ("Misroutes", f"{len(k['misroutes'])}/{len(k['known_team'])}", "pings with a known correct team"),
    ]
    if k["ack_times"]:
        cards.append(("Message → engineer ack", f"avg {_min_sec(sum(k['ack_times']) / len(k['ack_times']))}",
                      f"{k['within_kpi']}/{len(k['ack_times'])} within the 5-min KPI"))
    dev_team = sum(g["team_ok"] for g in k["dev"])
    hold_team = sum(g["team_ok"] for g in k["holdout"].values())
    cards.append(("Routing scorecard", f"{dev_team}/{len(k['dev'])} · {hold_team}/{len(k['holdout'])}",
                  "dev pings · unseen holdout pings"))
    return cards


def build_demo_page(runs, kpis):
    """Return the whole demo page as one HTML string."""
    conversations = [conversation_data(r) for r in runs]
    # "</" is escaped so a message can never close the <script> block early.
    data_json = json.dumps(conversations, ensure_ascii=False, indent=1).replace("</", "<\\/")
    cards = "\n".join(
        f'      <div class="kpi"><div class="kpi-label">{html.escape(label)}</div>'
        f'<div class="kpi-value">{html.escape(value)}</div><div class="kpi-note">{html.escape(note)}</div></div>'
        for label, value, note in kpi_cards(kpis))
    return (PAGE_TEMPLATE
            .replace("__LABEL__", html.escape(SYNTHETIC_LABEL))
            .replace("__MODE__", html.escape(config.MODE))
            .replace("__COUNT__", str(len(conversations)))
            .replace("__KPI_CARDS__", cards)
            .replace("__DATA__", data_json))


# The page itself. Placeholders like __DATA__ are filled in by build_demo_page().
PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Acme Dispatch Desk - chat demo (synthetic data)</title>
<style>
  :root {
    --brand: #464775; --accent: #6264a7; --accent-soft: #e8ebfa; --bg: #f5f5f5; --line: #e1dfdd;
    --text: #242424; --muted: #616161; --ok: #237b4b; --warn: #c4314b; --amber: #8a6d00;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; color: var(--text);
         background: var(--bg); font-size: 14px; }
  header { background: var(--brand); color: #fff; padding: 10px 18px; display: flex; align-items: center;
           justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  header h1 { font-size: 16px; margin: 0; font-weight: 600; }
  header .sub { font-size: 12px; opacity: .8; margin-left: 8px; font-weight: 400; }
  .synthetic { background: #fff4ce; color: #5c4600; border-radius: 12px; padding: 4px 12px; font-size: 12px;
               font-weight: 600; }
  .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px;
          padding: 10px 18px; background: #fff; border-bottom: 1px solid var(--line); }
  .kpi { border: 1px solid var(--line); border-radius: 6px; padding: 8px 10px; }
  .kpi-label { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .03em; }
  .kpi-value { font-size: 18px; font-weight: 600; margin: 2px 0; }
  .kpi-note { font-size: 11px; color: var(--muted); }
  main { display: grid; grid-template-columns: 300px 1fr 360px; height: calc(100vh - 150px); min-height: 520px; }
  #conv-list { border-right: 1px solid var(--line); overflow-y: auto; background: var(--bg); margin: 0;
               padding: 0; list-style: none; }
  #conv-list button { all: unset; box-sizing: border-box; display: grid; grid-template-columns: 36px minmax(0, 1fr) auto; align-items: center;
                      gap: 8px; width: 100%; padding: 9px 12px; cursor: pointer; border-left: 3px solid transparent; }
  #conv-list button:hover { background: #ebebeb; }
  #conv-list button[aria-current="true"] { background: #fff; border-left-color: var(--accent); }
  #conv-list button:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
  .avatar { flex-shrink: 0; width: 32px; height: 32px; border-radius: 50%; background: var(--accent); color: #fff; display: flex;
            align-items: center; justify-content: center; font-size: 12px; font-weight: 600; }
  .avatar.agent { background: var(--brand); }
  .conv-text { min-width: 0; }
  .conv-name { font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .conv-preview { color: var(--muted); font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .conv-meta { text-align: right; font-size: 11px; color: var(--muted); }
  .chip { display: inline-block; border-radius: 10px; padding: 1px 7px; font-size: 11px; font-weight: 600;
          background: #edebe9; color: var(--text); }
  .P1 { background: #fde7e9; color: var(--warn); } .P2 { background: #fff1e5; color: #a4410e; }
  .P3 { background: var(--accent-soft); color: var(--brand); } .P4 { background: #edebe9; color: var(--muted); }
  .outcome-ok { color: var(--ok); } .outcome-escalated { color: var(--warn); }
  #chat { display: flex; flex-direction: column; background: #fff; min-width: 0; }
  .chat-head { padding: 12px 18px; border-bottom: 1px solid var(--line); }
  .chat-head h2 { margin: 0 0 2px; font-size: 16px; }
  .chat-head .meta { color: var(--muted); font-size: 12px; }
  #messages { flex: 1; overflow-y: auto; padding: 14px 18px; background: var(--bg); }
  .day { text-align: center; color: var(--muted); font-size: 12px; margin: 4px 0 12px; }
  .msg { display: flex; gap: 8px; margin-bottom: 12px; max-width: 85%; }
  .msg.agent { margin-left: auto; flex-direction: row-reverse; }
  .bubble { background: #fff; border-radius: 6px; padding: 8px 12px; box-shadow: 0 1px 1px rgba(0,0,0,.08); }
  .msg.agent .bubble { background: var(--accent-soft); }
  .bubble .who { font-size: 12px; color: var(--muted); margin-bottom: 3px; }
  .bubble .who b { color: var(--text); font-weight: 600; margin-right: 6px; }
  .bubble .text { white-space: pre-wrap; line-height: 1.4; }
  aside { border-left: 1px solid var(--line); overflow-y: auto; background: #fff; padding: 12px 16px; }
  aside h3 { font-size: 12px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); margin: 16px 0 8px; }
  aside h3:first-child { margin-top: 0; }
  .event { display: grid; grid-template-columns: 62px 22px 1fr; gap: 4px; padding: 6px 0;
           border-bottom: 1px dashed var(--line); }
  .event .t { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 12px; color: var(--muted); }
  .event .title { font-weight: 600; }
  .event .detail { color: var(--muted); font-size: 12px; margin-top: 2px; }
  .event.dispatcher .title { color: var(--amber); } .event.lead .title { color: var(--warn); }
  .event.ack .title { color: var(--ok); }
  .a2a { border: 1px solid var(--line); border-left: 3px solid var(--brand); border-radius: 4px; padding: 6px 8px;
         margin-bottom: 8px; font-size: 12px; }
  .a2a .route { font-weight: 600; margin-bottom: 2px; }
  .a2a .route span { color: var(--muted); font-weight: 400; }
  dl { display: grid; grid-template-columns: 90px 1fr; gap: 3px 8px; margin: 0; font-size: 13px; }
  dt { color: var(--muted); } dd { margin: 0; }
  details { margin-top: 8px; font-size: 12px; } details li { margin-bottom: 4px; color: var(--muted); }
  footer { font-size: 11px; color: var(--muted); padding: 8px 18px; background: #fff; border-top: 1px solid var(--line); }
  @media (max-width: 1000px) {
    main { grid-template-columns: minmax(0, 1fr); height: auto; }
    .kpis { grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); padding: 8px 10px; }
    header h1 .sub { display: block; margin: 2px 0 0; }
    #conv-list { max-height: 260px; border-right: 0; border-bottom: 1px solid var(--line); }
    #messages { max-height: 520px; }
    aside { border-left: 0; border-top: 1px solid var(--line); }
  }
</style>
</head>
<body>
<header>
  <h1>Acme Dispatch Desk <span class="sub">IT dispatch chat demo · __COUNT__ conversations · __MODE__ mode · simulated clock</span></h1>
  <span class="synthetic" role="note">__LABEL__</span>
</header>
<section class="kpis" aria-label="KPI summary">
__KPI_CARDS__
</section>
<main>
  <ul id="conv-list" aria-label="Conversations"></ul>
  <section id="chat" aria-live="polite">
    <div class="chat-head"><h2 id="chat-title"></h2><div class="meta" id="chat-meta"></div></div>
    <div id="messages"></div>
  </section>
  <aside aria-label="Behind the scenes">
    <h3>Timeline</h3><div id="timeline"></div>
    <h3>Agent-to-agent messages</h3><div id="agents"></div>
    <h3>Ticket</h3><dl id="ticket"></dl>
    <details><summary>Why the agents decided this (work notes)</summary><ul id="notes"></ul></details>
  </aside>
</main>
<footer>__LABEL__. Every person, application, conversation and ticket on this page is made up. This is a
mock chat interface; it is not affiliated with any real company or product. Generated by
<code>python3 -m src.simulate_day</code>.</footer>

<script type="application/json" id="desk-data">
__DATA__
</script>
<script>
(function () {
  "use strict";
  var DATA = JSON.parse(document.getElementById("desk-data").textContent);
  var ICONS = { ticket: "\\u{1F3AB}", assign: "\\u{1F464}", notify: "\\u{1F514}", ack: "\\u2705",
                dispatcher: "\\u26A0\\uFE0F", lead: "\\u{1F6A8}", human: "\\u{1F9D1}" };

  // Small helper: make an element and set its text safely (never as HTML).
  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function initials(name) {
    return name.split(/\\s+/).map(function (w) { return w.charAt(0); }).slice(0, 2).join("").toUpperCase();
  }

  // Left panel: the list of conversations.
  var list = document.getElementById("conv-list");
  DATA.forEach(function (c) {
    var item = el("li");
    var button = el("button");
    button.type = "button";
    button.dataset.id = c.id;
    button.appendChild(el("span", "avatar", initials(c.user)));
    var middle = el("span", "conv-text");
    middle.appendChild(el("div", "conv-name", c.user));
    middle.appendChild(el("div", "conv-preview", c.preview));
    button.appendChild(middle);
    var meta = el("span", "conv-meta");
    meta.appendChild(el("div", null, c.sent.slice(5)));
    var chip = el("span", "chip " + c.priority, c.priority);
    meta.appendChild(chip);
    meta.appendChild(el("span", "outcome-" + c.outcome, c.outcome === "ok" ? " \\u2713" : " \\u26A0"));
    button.appendChild(meta);
    button.title = c.id + " - " + c.scenario + (c.outcome === "ok" ? "" : " - escalated");
    button.addEventListener("click", function () { show(c.id); });
    item.appendChild(button);
    list.appendChild(item);
  });

  function show(id) {
    var c = DATA.filter(function (x) { return x.id === id; })[0] || DATA[0];
    Array.prototype.forEach.call(list.querySelectorAll("button"), function (b) {
      b.setAttribute("aria-current", b.dataset.id === c.id ? "true" : "false");
    });

    document.getElementById("chat-title").textContent = c.user;
    document.getElementById("chat-meta").textContent =
      c.site + " \\u00B7 " + c.id + " \\u00B7 " + c.scenario + " \\u00B7 " + c.priority + " \\u00B7 sent " + c.sent + " IST";

    var messages = document.getElementById("messages");
    messages.replaceChildren(el("div", "day", c.day + " (IST)"));
    c.chat.forEach(function (m) {
      var row = el("div", "msg " + m.side);
      row.appendChild(el("span", "avatar" + (m.side === "agent" ? " agent" : ""),
                         m.side === "agent" ? "IA" : initials(m.name)));
      var bubble = el("div", "bubble");
      var who = el("div", "who");
      who.appendChild(el("b", null, m.name));
      who.appendChild(document.createTextNode(m.time));
      bubble.appendChild(who);
      bubble.appendChild(el("div", "text", m.text));
      row.appendChild(bubble);
      messages.appendChild(row);
    });
    messages.scrollTop = 0;

    var timeline = document.getElementById("timeline");
    timeline.replaceChildren();
    c.timeline.forEach(function (e) {
      var row = el("div", "event " + e.type);
      row.appendChild(el("span", "t", e.time));
      row.appendChild(el("span", null, ICONS[e.type] || "\\u2022"));
      var body = el("div");
      body.appendChild(el("div", "title", e.title));
      if (e.detail) body.appendChild(el("div", "detail", e.detail));
      row.appendChild(body);
      timeline.appendChild(row);
    });

    var agents = document.getElementById("agents");
    agents.replaceChildren();
    c.agents.forEach(function (a) {
      var box = el("div", "a2a");
      var route = el("div", "route", a.from + " \\u2192 " + a.to + " ");
      route.appendChild(el("span", null, a.time));
      box.appendChild(route);
      box.appendChild(el("div", null, a.text));
      agents.appendChild(box);
    });

    var ticket = document.getElementById("ticket");
    ticket.replaceChildren();
    Object.keys(c.ticket).forEach(function (k) {
      ticket.appendChild(el("dt", null, k));
      ticket.appendChild(el("dd", null, c.ticket[k]));
    });
    var notes = document.getElementById("notes");
    notes.replaceChildren();
    c.notes.forEach(function (n) { notes.appendChild(el("li", null, n)); });

    try { history.replaceState(null, "", "#" + c.id); } catch (err) { /* e.g. some file:// pages */ }
  }

  show((location.hash || "").slice(1) || DATA[0].id);
})();
</script>
</body>
</html>
"""
