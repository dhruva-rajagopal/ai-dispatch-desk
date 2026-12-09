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
