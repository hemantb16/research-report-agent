TODO(Hemant): write the planner prompt here. The agent refuses to run until this line is gone.

Placeholders the code fills in (write them exactly like this):
- {question}  the user's question
- {history}   earlier questions and reports from this session ("" if none)
- {tools}     the tool names with a one-line description each

The planner must return 3-5 sub-questions, each with one tool: wikipedia_search, arxiv_search or sql_query.
The JSON format is enforced by the code (see agent/schemas.py, class Plan), so the prompt does not need to describe it.
