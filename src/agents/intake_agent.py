"""
intake_agent.py: the Intake Agent for the Acme Global Foods IT Dispatch Desk.

What it does, in plain English
------------------------------
1. Replies straight away to whatever the user typed (target: first reply within 60 seconds).
2. Reads the message and picks out any details already given: which application, how many
   people are affected, and how urgent it is.
3. Asks, one question at a time, ONLY for the details that are still missing.
4. Picks the resolver team using data/knowledge_base.csv. If it is not sure, it ASKS rather
   than guesses (see docs/adr/0002-ask-dont-guess.md).
5. Works out priority P1-P4 from impact x urgency.
6. Builds a draft ServiceNow-style ticket (a Python dict, printed as JSON) with status
   "New - unassigned".
7. Hands the ticket to the Roster Agent with an "assign_ticket" message, records the reply in the
   ticket, and tells the user who is handling it (session 3).

How this file is organised
--------------------------
  PART 1  Settings and the priority matrix
  PART 2  Routing: knowledge-base lookup (plain Python in every mode, so it is predictable)
  PART 3  The "brain": reading messages and writing replies.
          MockBrain (below) uses simple rules. A later ClaudeBrain will do the same jobs
          with the Claude API. MODE in src/config.py decides which one is used.
  PART 4  The conversation manager (IntakeAgent): tracks what is missing, asks, builds the ticket.

Important: there are NO test-specific answers in this file. Everything is general rules.
"""

import csv
import re
import time
from pathlib import Path

from src import config
from src.agents.messages import make_message


# =============================================================================
# PART 1: Settings and the priority matrix
# =============================================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]
KNOWLEDGE_BASE_FILE = PROJECT_ROOT / "data" / "knowledge_base.csv"

# The details the agent must collect, in the order it asks for them.
INTAKE_FIELDS = ["name", "site", "issue", "application", "impact", "urgency"]

# Where a ticket goes if the agent could not work out the team.
HUMAN_REVIEW_GROUP = "Dispatch Desk (human review)"

# Priority matrix: (impact, urgency) -> priority. The same table is in CLAUDE.md.
#
#                    Urgency High   Urgency Medium   Urgency Low
#   Impact High          P1              P2              P3
#   Impact Medium        P2              P3              P4
#   Impact Low           P3              P4              P4
#
PRIORITY_MATRIX = {
    ("High", "High"): "P1",   ("High", "Medium"): "P2",   ("High", "Low"): "P3",
    ("Medium", "High"): "P2", ("Medium", "Medium"): "P3", ("Medium", "Low"): "P4",
    ("Low", "High"): "P3",    ("Low", "Medium"): "P4",    ("Low", "Low"): "P4",
}

# ServiceNow writes impact and urgency as numbers: 1 = High, 2 = Medium, 3 = Low.
SERVICENOW_LEVEL = {"High": "1 - High", "Medium": "2 - Medium", "Low": "3 - Low"}


def work_out_priority(impact, urgency):
    """Look up the priority for an impact level and an urgency level."""
    return PRIORITY_MATRIX[(impact, urgency)]


# Ticket numbers: INC0010001, INC0010002, ... (restarts each time the program starts).
_ticket_counter = {"next": config.FIRST_TICKET_NUMBER}


def next_ticket_number():
    number = f"INC{_ticket_counter['next']:07d}"
    _ticket_counter["next"] += 1
    return number


# =============================================================================
# PART 2: Routing (which resolver team?)
# =============================================================================
#
# For every application in the knowledge base we count points:
#   +3 if the user typed the application's exact name (e.g. "ColdChain Tracker")
#   +1 for each of its keywords the user used (e.g. "freezer", "temperature")
# Each team's score is the total over its applications.
#
# The agent is CONFIDENT only if the best team has at least 1 point AND strictly more
# points than any other team. Otherwise (no match, or a tie) it asks a clarifying question.

APP_NAME_POINTS = 3
KEYWORD_POINTS = 1


def load_knowledge_base(path=KNOWLEDGE_BASE_FILE):
    """Read knowledge_base.csv into a list of dicts; keywords become a list."""
    applications = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            row["keywords"] = [k.strip().lower() for k in row["keywords"].split(";") if k.strip()]
            applications.append(row)
    return applications


def mentions(phrase, text):
    """
    True if `phrase` appears in `text` as whole words. Plural and -ing endings are allowed:
    'printer' matches 'printers', 'sync' matches 'syncing', but 'lab' does NOT match 'label'.
    """
    pattern = r"\b" + re.escape(phrase.lower()) + r"(?:s|es|ing)?\b"
    return re.search(pattern, text.lower()) is not None


def route_to_team(text, knowledge_base):
    """
    Score every resolver team against the user's text. Returns a dict:
      confident    True if one team clearly wins
      team         the winning team (None if not confident)
      application  the best-matching application in that team (None if not confident)
      candidates   when it is a tie: the best application of each tied team (to ask about)
      reason       a plain-English explanation, saved in the ticket's work notes
    """
    team_points = {}
    team_matches = {}
    team_best_app = {}  # team -> (application name, (points, characters matched))

    for app in knowledge_base:
        points = 0
        matched = []
        if mentions(app["application"], text):
            points += APP_NAME_POINTS
            matched.append(app["application"])
        for keyword in app["keywords"]:
            if mentions(keyword, text):
                points += KEYWORD_POINTS
                matched.append(keyword)
        if points == 0:
            continue

        team = app["resolver_team"]
        team_points[team] = team_points.get(team, 0) + points
        team_matches.setdefault(team, []).extend(matched)
        # Inside a team, the "best" application has most points; ties go to the longer match
        # (so "citrix gateway" beats plain "citrix").
        strength = (points, sum(len(m) for m in matched))
        if team not in team_best_app or strength > team_best_app[team][1]:
            team_best_app[team] = (app["application"], strength)

    ranking = sorted(team_points.items(), key=lambda item: item[1], reverse=True)
    if not ranking:
        return {"confident": False, "team": None, "application": None, "candidates": [],
                "reason": "No application name or keyword from the knowledge base was mentioned."}

    best_team, best_points = ranking[0]
    runner_up_points = ranking[1][1] if len(ranking) > 1 else 0

    if best_points > runner_up_points:
        matched_words = ", ".join(f"'{m}'" for m in team_matches[best_team])
        return {"confident": True, "team": best_team,
                "application": team_best_app[best_team][0], "candidates": [],
                "reason": f"Routed to {best_team}: matched {matched_words} "
                          f"({best_points} points; next best team had {runner_up_points})."}

    tied_teams = [team for team, points in ranking if points == best_points]
    return {"confident": False, "team": None, "application": None,
            "candidates": [team_best_app[team][0] for team in tied_teams],
            "reason": f"Tie between {', '.join(tied_teams)} ({best_points} points each)."}


# =============================================================================
# PART 3: The "brain": reading messages and writing replies
# =============================================================================
#
# MockBrain is rule-based: it looks for words and number patterns. It is predictable and free,
# but it will miss unusual wording. A future ClaudeBrain will offer the same methods
# (is_greeting_only, is_unsure, read_impact, read_urgency, write_reply), so the rest of the
# agent will not need to change.

GREETING_WORDS = {
    "hi", "hello", "hey", "hiya", "morning", "afternoon", "evening", "good", "anyone", "there",
    "anybody", "someone", "somebody", "is", "any", "one", "team", "desk", "help", "please", "i",
    "need", "support", "dispatch", "can", "you", "me", "thanks", "thank", "ok", "okay",
}

UNSURE_PATTERN = r"\b(?:not sure|no idea|don'?t know|dunno|unsure)\b"

# --- Impact: how many people are affected? -----------------------------------
# Thresholds: 1-4 people = Low, 5-50 = Medium, 51 or more = High.
PEOPLE_WORDS = (r"(?:users?|people|staff|colleagues?|employees?|agents?|planners?|engineers?|"
                r"developers?|members?|shoppers?|customers?)")

COUNT_PATTERNS = [
    r"\b(\d+)\s+(?:[a-z-]+\s+){0,3}?" + PEOPLE_WORDS + r"\b",   # "300 users", "20 customer service agents"
    r"\b(\d+)\s+of\s+us\b",                                     # "6 of us"
    r"\bteam\s+of\s+(\d+)\b",                                   # "team of 10"
]

# Used only when no number is given. Checked in this order: High, then Medium, then Low.
IMPACT_WORD_RULES = [
    ("High", "a whole site or all customers", [
        r"\b(?:whole|entire|all)\s+(?:of\s+)?(?:the\s+|our\s+)?(?:[a-z]+\s+)?"
        r"(?:plant|site|office|building|warehouse|factory|company|region|country|business)\b",
        r"\b(?:all|every)\s+(?:of\s+)?(?:the\s+|our\s+)?(?:[a-z]+\s+)?"
        r"(?:customers|shoppers|distributors|stores|sites|plants|offices)\b",
    ]),
    ("Medium", "some people or one team", [
        r"\b(?:some|several|a few|many|a number of)\s+(?:of\s+)?(?:our\s+|the\s+)?"
        r"(?:customers|shoppers|users|people|colleagues|distributors|stores)\b",
        r"\b(?:our|my|the|whole)\s+(?:[a-z]+\s+){0,2}?team\b",
    ]),
    ("Low", "one person or nobody", [
        r"\b(?:only|just)\s+(?:affects\s+)?me\b",
        r"\baffects\s+(?:only\s+)?me\b",
        r"\bmy\s+(?:laptop|pc|computer|desktop|phone|mobile)\b",
        r"\b(?:nobody|no one|no users?)\s+(?:is\s+|are\s+)?affected\b",
        r"\bnew\s+(?:joiner|starter|hire)\b",
    ]),
]

# --- Urgency: how quickly must it be fixed? -----------------------------------
# Checked top to bottom; the FIRST rule that matches wins. The order matters:
# "not urgent" must win over "urgent", and "no workaround" must win over "workaround".
DAYS = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"

URGENCY_RULES = [
    ("Low", "the user says it can wait", [
        r"\bnot urgent\b", r"\bno rush\b", r"\bno hurry\b", r"\bnot a priority\b",
        r"\blow priority\b", r"\bjust letting you know\b", r"\bwhenever\b",
    ]),
    ("High", "urgent, an outage, no workaround, or a deadline today", [
        r"\burgent\b", r"\basap\b", r"\bemergency\b", r"\boutage\b",
        r"\b(?:is|are|went|gone)\s+down\b", r"\bno workaround\b",
        r"\bnobody can\b", r"\bno one can\b", r"\btonight\b",
        r"\b(?:by|before)\s+(?:today|end of (?:the )?day|eod|\d{1,2}[:.]\d{2})",
    ]),
    ("Medium", "a workaround exists or the service is degraded", [
        r"\bworkaround\b", r"\bfor now\b", r"\bmanually\b", r"\bcan use\b", r"\bcan keep\b",
        r"\bstill (?:go|goes|going|work|works|working|connect|connects|running|runs)\b",
        r"\bslow\b", r"\bintermittent",
    ]),
    ("High", "work is stopped", [
        r"\bblocked\b", r"\bcannot\b", r"\bcan'?t\b", r"\bunable to\b", r"\bstopped\b",
    ]),
    ("Low", "the deadline is a later day, or it is a request", [
        rf"\bby (?:{DAYS}|tomorrow|next week)\b",
        rf"\b(?:starts?|starting|from|on) (?:on )?{DAYS}\b",
        r"\bnext week\b",
        r"\bplease (?:give|grant|add|create|set up|provide)\b",
    ]),
]

QUESTIONS = {
    "name": "Could I take your name, please?",
    "site": "Which site and country are you working from?",
    "issue": "What's going wrong? If you see an error message, please paste it in.",
    "application": "Which application or system is affected? For example HarvestERP, AcmeMail or the VPN.",
    "impact": "How many people are affected: just you, your team, or a whole site?",
    "urgency": "How urgent is it? Is work completely stopped, do you have a workaround for now, "
               "or is there a deadline?",
}


def normalise(text):
    """Lower-case the text and straighten curly apostrophes, so the patterns match reliably."""
    return text.lower().replace("’", "'").replace("‘", "'")


class MockBrain:
    """Mock mode: simple, predictable rules. No AI calls, no API keys."""

    def is_greeting_only(self, message):
        """True for messages like 'hi' or 'hello? anyone there??' that describe no problem."""
        words = re.findall(r"[a-z']+", normalise(message))
        return all(word in GREETING_WORDS for word in words)

    def is_unsure(self, message):
        return re.search(UNSURE_PATTERN, normalise(message)) is not None

    def read_impact(self, text):
        """Return (level, reason), or (None, None) if the text doesn't say."""
        text = normalise(text)
        counts = []
        for pattern in COUNT_PATTERNS:
            counts += [int(n) for n in re.findall(pattern, text)]
        if counts:
            people = max(counts)
            level = "High" if people >= 51 else "Medium" if people >= 5 else "Low"
            return level, f"{people} people affected (1-4 Low, 5-50 Medium, 51+ High)"
        for level, meaning, patterns in IMPACT_WORD_RULES:
            for pattern in patterns:
                match = re.search(pattern, text)
                if match:
                    return level, f"'{match.group(0)}' means {meaning}"
        return None, None

    def read_urgency(self, text):
        """Return (level, reason), or (None, None) if the text doesn't say."""
        text = normalise(text)
        for level, meaning, patterns in URGENCY_RULES:
            for pattern in patterns:
                match = re.search(pattern, text)
                if match:
                    return level, f"'{match.group(0)}' means {meaning}"
        return None, None

    def write_reply(self, kind, first_name=None, opening=False, field=None, retry=False,
                    after_unsure=False, candidates=None, application=None, ticket=None):
        """Write the agent's next chat message. kind is 'ask', 'done' or 'assigned'."""
        parts = []

        # How the message starts
        if opening:
            hello = f"Hi {first_name}" if first_name else "Hi there"
            parts.append(f"{hello}, thanks for messaging the Acme Global Foods IT Dispatch Desk. "
                         "I'm the desk's virtual assistant and I'll get this logged for you right away.")
            if application:
                parts.append(f"I can see this is about {application}.")
        elif retry:
            parts.append("Sorry, I didn't quite catch that.")
        elif after_unsure:
            parts.append("No problem.")
        else:
            parts.append("Thanks.")

        # The question, or the confirmation
        if kind == "ask":
            if field == "application" and candidates:
                options = ", ".join(candidates[:-1]) + " or " + candidates[-1]
                parts.append(f"So I can send this to the right team: is it about {options}?")
            else:
                parts.append(QUESTIONS[field])
        elif kind == "done":
            if ticket["assignment_group"] == HUMAN_REVIEW_GROUP:
                parts.append(f"I've logged this as {ticket['number']} and passed it to a human "
                             "dispatcher, who will get it to the right team.")
            else:
                if ticket["priority"] == "P1":
                    parts.append("This sounds like a major outage, so I'm treating it as P1.")
                parts.append(f"I've logged it as {ticket['number']} ({ticket['priority']}) for the "
                             f"{ticket['assignment_group']} team ({ticket['cmdb_ci']}).")
                if ticket["needs_dispatcher_review"]:
                    parts.append("A human dispatcher will double-check the details I couldn't confirm.")
            parts.append("An engineer will pick it up shortly and I'll keep you posted here.")
        elif kind == "assigned":
            parts = [f"Update on {ticket['number']}: {ticket['assigned_to']} from the "
                     f"{ticket['assignment_group']} team has it and will contact you shortly."]
        elif kind == "to_human":
            parts = [f"Update on {ticket['number']}: a dispatcher, {ticket['assigned_to']}, is "
                     "picking this up and will contact you shortly."]

        return " ".join(parts)


def get_brain():
    """Choose the brain based on MODE in src/config.py."""
    if config.MODE == "mock":
        return MockBrain()
    if config.MODE == "live":
        raise NotImplementedError(
            'Live mode (Claude API) is planned for session 5. For now set MODE = "mock" in src/config.py.')
    raise ValueError(f'Unknown MODE {config.MODE!r} in src/config.py: use "mock" or "live".')


# =============================================================================
# PART 4: The conversation manager
# =============================================================================

def clean_name(text):
    """'I'm Meera Kulkarni' -> 'Meera Kulkarni'."""
    return re.sub(r"^(?:hi,?\s+)?(?:i'?m|i am|my name is|this is|it's)\s+", "", text.strip(),
                  flags=re.IGNORECASE).strip(" .!")


def shorten(text, limit=80):
    """First sentence of the text, cut to `limit` characters, for the ticket's short description."""
    first_sentence = re.split(r"(?<=[.!?])\s", text.strip())[0]
    return first_sentence if len(first_sentence) <= limit else first_sentence[:limit - 3] + "..."


class IntakeAgent:
    """
    One conversation with one user.

    Usage:
        agent = IntakeAgent(profile={"name": "Ravi Subramanian", "site": "Chennai, India"},
                            opened_at="2026-12-15 08:02")
        reply = agent.handle("HarvestERP is down for the whole plant ...")
        ... keep calling agent.handle(user_reply) until agent.finished is True ...
        agent.ticket   # the draft ticket (a dict)

    `profile` is what the chat tool already knows about the user (MS Teams shows their name
    and office). If it is empty, the agent asks for name and site too.
    """

    def __init__(self, profile=None, opened_at=None, brain=None, knowledge_base=None):
        profile = profile or {}
        self.brain = brain or get_brain()
        self.knowledge_base = knowledge_base or load_knowledge_base()
        self.opened_at = opened_at

        self.details = {field: None for field in INTAKE_FIELDS}   # what we know so far
        self.details["name"] = profile.get("name") or None
        self.details["site"] = profile.get("site") or None
        self.team = None
        self.route = None
        self.reasons = {}                                         # why we decided each detail
        self.times_asked = {field: 0 for field in INTAKE_FIELDS}
        self.gave_up_on = []                                      # details still missing after 2 asks
        self.awaiting = None                                      # what the last question was about

        self.user_messages = []
        self.transcript = []
        self.ticket = None
        self.finished = False
        self.first_reply_seconds = None

    # ---- the main entry point --------------------------------------------------
    def handle(self, message):
        """Take one message from the user and return the agent's reply."""
        started = time.perf_counter()
        message = message.strip()
        is_first_message = not self.user_messages
        self.user_messages.append(message)
        self.transcript.append({"from": "user", "text": message})

        if self.finished:
            reply = f"This is already logged as {self.ticket['number']}. An engineer will be in touch shortly."
        else:
            # The first message is the issue description, unless it is just "hi".
            if is_first_message and not self.brain.is_greeting_only(message):
                self.details["issue"] = message
            self._take_direct_answer(message)
            self._understand_everything_so_far()
            reply = self._next_reply()

        self.transcript.append({"from": "agent", "text": reply})
        if self.first_reply_seconds is None:
            self.first_reply_seconds = time.perf_counter() - started
        return reply

    # ---- what the agent currently thinks -----------------------------------------
    def current_priority(self):
        """Priority if impact AND urgency are both known, otherwise None."""
        if self.details["impact"] in SERVICENOW_LEVEL and self.details["urgency"] in SERVICENOW_LEVEL:
            return work_out_priority(self.details["impact"], self.details["urgency"])
        return None

    def snapshot(self):
        """What the agent has decided so far (the evals check this after the first message)."""
        return {"team": self.team, "priority": self.current_priority()}

    # ---- the steps inside handle() -----------------------------------------------
    def _take_direct_answer(self, message):
        """Name, site and issue are free text: if we just asked for one, take the reply as the answer."""
        field = self.awaiting
        if field not in ("name", "site", "issue") or not message or self.brain.is_unsure(message):
            return
        if field == "issue" and self.brain.is_greeting_only(message):
            return
        self.details[field] = clean_name(message) if field == "name" else message

    def _understand_everything_so_far(self):
        """Re-read everything the user has said and update application, team, impact and urgency."""
        all_text = " ".join(self.user_messages)

        self.route = route_to_team(all_text, self.knowledge_base)
        if self.route["confident"]:
            self.team = self.route["team"]
            self.details["application"] = self.route["application"]
            self.reasons["application"] = self.route["reason"]

        for field, reader in (("impact", self.brain.read_impact), ("urgency", self.brain.read_urgency)):
            level, reason = reader(all_text)
            if level:
                self.details[field] = level
                self.reasons[field] = reason
                if field in self.gave_up_on:
                    self.gave_up_on.remove(field)

    def _next_reply(self):
        """Ask about the first missing detail, or, if nothing is missing, create the ticket."""
        opening = len(self.user_messages) == 1
        first_name = self.details["name"].split()[0] if self.details["name"] else None

        while True:
            missing = [f for f in INTAKE_FIELDS if self.details[f] is None and f not in self.gave_up_on]
            if not missing:
                break
            field = missing[0]
            if self.times_asked[field] >= config.MAX_ASKS_PER_FIELD:
                self.gave_up_on.append(field)   # stop asking; the dispatcher will check it
                continue
            self.times_asked[field] += 1
            self.awaiting = field
            return self.brain.write_reply(
                "ask", first_name=first_name, opening=opening, field=field,
                retry=self.times_asked[field] > 1,
                after_unsure=self.brain.is_unsure(self.user_messages[-1]),
                candidates=self.route["candidates"] if field == "application" else None,
                application=self.details["application"])

        self.awaiting = None
        self.ticket = self._build_ticket()
        self.finished = True
        return self.brain.write_reply("done", first_name=first_name, opening=opening, ticket=self.ticket,
                                      after_unsure=self.brain.is_unsure(self.user_messages[-1]))

    def _build_ticket(self):
        """Build the draft ServiceNow-style ticket."""
        # Work notes explain every decision, so a human can check the agent's reasoning.
        notes = []
        if "application" in self.reasons:
            notes.append(self.reasons["application"])
        for field in ("impact", "urgency"):
            if field in self.reasons:
                notes.append(f"{field.capitalize()} {self.details[field]} because {self.reasons[field]}.")

        # If the user could not tell us impact or urgency, assume Medium and flag it.
        impact = self.details["impact"] or "Medium"
        urgency = self.details["urgency"] or "Medium"
        assumed = [f for f in ("impact", "urgency") if self.details[f] is None]
        priority = work_out_priority(impact, urgency)
        notes.append(f"Priority {priority} = impact {impact} x urgency {urgency}.")
        if assumed:
            notes.append(f"Provisional: {' and '.join(assumed)} assumed Medium because the user "
                         "could not say. Dispatcher to confirm.")
        if self.gave_up_on:
            notes.append(f"Still missing after {config.MAX_ASKS_PER_FIELD} questions: "
                         f"{', '.join(self.gave_up_on)}.")

        issue = self.details["issue"] or "No description given"
        return {
            "number": next_ticket_number(),
            "state": "New - unassigned",
            "opened_at": self.opened_at,
            "contact_type": "Chat",
            "created_by": f"Intake Agent ({config.MODE} mode)",
            "caller": self.details["name"] or "unknown",
            "location": self.details["site"] or "unknown",
            "cmdb_ci": self.details["application"] or "unknown",   # the affected application
            "short_description": shorten(issue),
            "description": issue,
            "assignment_group": self.team or HUMAN_REVIEW_GROUP,
            "assigned_to": None,
            "impact": SERVICENOW_LEVEL[impact],
            "urgency": SERVICENOW_LEVEL[urgency],
            "priority": priority,
            "needs_dispatcher_review": bool(self.gave_up_on),
            "missing_details": list(self.gave_up_on),
            "work_notes": notes,
            "chat_transcript": list(self.transcript),
        }

    # ---- hand-off to the Roster Agent (session 3) -----------------------------------
    def assignment_request(self, when):
        """The message this agent sends to the Roster Agent once the ticket is ready."""
        t = self.ticket
        return make_message(
            when, "Intake Agent", "Roster Agent", "agent",
            f"Please assign {t['number']} ({t['assignment_group']}, {t['priority']}): "
            f"\"{t['short_description']}\" Time now: {when:%Y-%m-%d %H:%M} IST.",
            {"request": "assign_ticket", "ticket_number": t["number"], "team": t["assignment_group"],
             "priority": t["priority"], "when": when})

    def record_assignment(self, reply, when):
        """
        Store the Roster Agent's reply in the ticket and return the chat message for the user
        (or None if nobody could be assigned).
        """
        data = reply["data"]
        t = self.ticket
        t["assigned_at"] = when.strftime("%Y-%m-%d %H:%M:%S")
        if data["status"] in ("assigned", "to_dispatcher"):
            owner = data["engineer"] if data["status"] == "assigned" else data["dispatcher"]
            t["assigned_to"] = owner["name"]
            t["assigned_to_id"] = owner["person_id"]
            t["assigned_shift"] = f"{data['shift_name']} shift of {data['shift_date']:%Y-%m-%d}"
            t["state"] = "Assigned - awaiting acknowledgement"
            t["work_notes"].append(data.get("reason", reply["text"]))
            first_name = self.details["name"].split()[0] if self.details["name"] else None
            kind = "assigned" if data["status"] == "assigned" else "to_human"
            return self.brain.write_reply(kind, first_name=first_name, ticket=t)
        t["work_notes"].append(reply["text"])
        return None
