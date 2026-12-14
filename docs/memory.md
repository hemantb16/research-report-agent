# Memory: checkpoints vs conversation history

| | Checkpoints | Conversation history |
|---|---|---|
| What | Full graph state after every node | Question and final report per turn |
| Key | `thread_id` = one research run | `session_id` = one conversation |
| Written by | LangGraph `PostgresSaver` (its own tables) | `agent/memory.py` (`conversation_history` table) |
| Used for | Resuming a crashed run, inspecting each step (`get_state_history`) | Giving follow-up questions the earlier context |

Why separate: a checkpoint is a technical snapshot of one run (plans, raw sources, flags); feeding all
of that into the next question would flood the context window. The history table keeps only what a
person would remember of the conversation: what was asked and what the answer was. The last 3 turns
of a session, each report cut to 2000 characters, become `{history}` in the planner and writer prompts.

Tested in `tests/test_memory.py` (needs PostgreSQL).
