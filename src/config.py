"""
config.py: the project's settings in one place.

Change MODE to switch how the agents handle language:
  "mock": simple rules, no AI calls, no API keys (the default, and the only mode that exists yet)
  "live": will use the Claude API for the language parts (planned for session 5)
"""

MODE = "mock"

# The agent's own target for its first reply (the business KPI is 5 minutes).
FIRST_RESPONSE_TARGET_SECONDS = 60

# How many times the agent asks for the same detail before giving up and
# flagging the ticket for the human dispatcher.
MAX_ASKS_PER_FIELD = 2

# Ticket numbers start at INC0010001.
FIRST_TICKET_NUMBER = 10001

# ----------------------------------------------------------------------------
# Session 3: shifts, assignment and the fallback ladder
# ----------------------------------------------------------------------------

# Shift start times (IST). Every shift lasts SHIFT_LENGTH_HOURS.
SHIFTS = [("Morning", "06:00"), ("Afternoon", "14:00"), ("Night", "22:00")]
SHIFT_LENGTH_HOURS = 8

# The outgoing shift stays this long after the next shift starts (handover).
# New tickets always go to the INCOMING shift; the outgoing shift is backup.
HANDOVER_OVERLAP_MINUTES = 30

# Fallback ladder, counted from the moment a ticket is assigned to an engineer:
ACK_TIMEOUT_MINUTES = 3        # no acknowledgement by then -> alert the shift dispatcher
TEAM_LEAD_EXTRA_MINUTES = 5    # still none this long after that -> alert the shift team lead

# Simulated clock (nothing really waits): how long simulated people take to respond.
SIMULATED_USER_REPLY_SECONDS = 30      # a user answering one of the agent's questions
SIMULATED_ENGINEER_ACK_SECONDS = 90    # an engineer who does acknowledge (engineer_acknowledges = yes)
