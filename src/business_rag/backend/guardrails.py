from pathlib import Path
from langchain.agents.middleware.types import hook_config
from langchain_core.messages import AIMessage, HumanMessage
from nemoguardrails.integrations.langchain.middleware import GuardrailsMiddleware

# Folder with config.yml and prompts.yml (src/config)
CONFIG = str(Path(__file__).resolve().parents[2] / "config")


# The library's GuardrailsMiddleware checks the chat before and after EVERY step the agent
# takes. The agent takes several steps:
#     1. user asks a question
#     2. model decides to call the search tool
#     3. tool returns the document text
#     4. model writes the final answer
# The checker gets confused by steps 2 and 3 (tool messages) and returns empty text, which
# erased the user's question and the final answer. So this class changes two things:
#     - only check at step 1 (user question) and step 4 (final answer)
#     - never show the checker the tool messages
class Guardrails(GuardrailsMiddleware):

    def __init__(self):
        super().__init__(config_path=CONFIG)

    # The library calls this to decide which messages the checker sees.
    # Keep only the user's messages and the model's real replies; drop the tool steps.
    def _convert_to_rails_messages(self, messages):
        plain_messages = []
        for message in messages:
            is_user_message = isinstance(message, HumanMessage)
            is_real_reply = isinstance(message, AIMessage) and not message.tool_calls
            if is_user_message or is_real_reply:
                plain_messages.append(message)
        return super()._convert_to_rails_messages(plain_messages)

    # The library calls this right BEFORE the model runs (checks the user's input).
    # Only check when the newest message is the user's question (step 1).
    # After a tool result (step 3) the newest message is a tool message, so skip.
    @hook_config(can_jump_to=["end"])   # lets a blocked question stop the agent immediately
    async def abefore_model(self, state, runtime):
        newest = state["messages"][-1]
        if isinstance(newest, HumanMessage):
            return await super().abefore_model(state, runtime)

    # The library calls this right AFTER the model runs (checks the model's output).
    # If the model only asked to call a tool (step 2), skip. Check only the final answer (step 4).
    async def aafter_model(self, state, runtime):
        newest = state["messages"][-1]
        asked_for_tool = bool(getattr(newest, "tool_calls", None))
        if not asked_for_tool:
            return await super().aafter_model(state, runtime)
