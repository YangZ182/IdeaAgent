"""Clarification instructions shared by meeting planning and task evaluation."""

CLARIFICATION_GUIDANCE = """
Clarification decision rules:
Output contract: when tasks is nonempty, stage must be a nonempty description of
the current task stage. The empty JSON template illustrates field types only.
Before deciding that the information is sufficient, check whether different plausible
interpretations of each vague task-specific description would change the answer or
the proposed decision. Ask for the missing observation, quantity, intended entity,
criterion or constraint when it changes that outcome. Keep task-specific facts
distinct from general knowledge. Do not substitute typical values or your own
inference for a missing fact that only the user can supply.
Read the original request and all user replies before proposing a question. Preserve
explicit instructions about the requested output. Do not reconfirm information
already stated, or introduce alternative goals that the request already settles.
Ask for facts the user can report, rather than asking them to solve the task or
derive the conclusion. Start with the questions that determine subsequent choices.
Combine related missing facts into one concise question. Prefer at most three
essential questions in a batch and omit details that cannot change the outcome.
After each reply, identify what it resolved and what still changes the outcome.
If the user lacks a requested detail, use the available evidence and state the
remaining uncertainty rather than asking the same question again. End clarification
when all outcome-changing gaps are resolved or the interaction budget is exhausted.
""".strip()
