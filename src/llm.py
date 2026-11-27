"""Small Claude adapter. The agent itself depends only on respond()."""
from .agent import SYSTEM


class ClaudeModel:
    def __init__(self, model: str):
        from anthropic import Anthropic
        self.client = Anthropic(timeout=45.0, max_retries=1)
        self.model = model

    def respond(self, messages: list, tools: list) -> dict:
        response = self.client.messages.create(
            model=self.model, max_tokens=1400, system=SYSTEM,
            messages=messages, tools=tools,
        )
        return {"content": [block.model_dump(exclude_none=True) for block in response.content],
                "stop_reason": response.stop_reason}
