"""Run with python -m src.cli, or --demo for a scripted, offline loop."""
import argparse
import json
import os

from .agent import BenefitsAgent, LIMITATIONS


class DemoModel:
    """Scripted messages: no LLM, no eligibility calculation, no API bill."""
    def __init__(self):
        self.step = 0

    def respond(self, messages, tools):
        self.step += 1
        if self.step == 1:
            return {"content": [{"type": "tool_use", "id": "demo_update",
                "name": "update_household", "input": {"updates": {
                    "state": "NY", "n_adults": 1, "n_children": 2,
                    "adults.0.employment_income": 24000}}}]}
        if self.step == 2:
            return {"content": [{"type": "tool_use", "id": "demo_screen",
                                 "name": "screen_benefits", "input": {}}]}
        return {"content": [{"type": "text", "text":
            "Income recorded as $24,000/year. Screening was blocked because "
            "other answers are unknown. What are the household members' ages?"}]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="scripted offline demo; no real results")
    args = parser.parse_args()
    if args.demo:
        agent = BenefitsAgent(DemoModel())
        print("SCRIPTED DEMO — no live LLM or benefit calculation")
        print(agent.reply("I live in NY, one adult and two children. My gross wages are $2,000/month."))
        print(json.dumps(agent.state.snapshot(), indent=2))
        return
    from dotenv import load_dotenv
    load_dotenv()
    if not os.environ.get("ANTHROPIC_API_KEY") or not os.environ.get("ANTHROPIC_MODEL"):
        parser.error("Set ANTHROPIC_API_KEY and ANTHROPIC_MODEL in .env, or use --demo.")
    from .llm import ClaudeModel
    from .stopping import load_policy
    model = ClaudeModel(os.environ["ANTHROPIC_MODEL"])
    agent = BenefitsAgent(model, policy=load_policy())
    print("NY Benefits research prototype. /reset starts over; /quit exits.")
    print("Conversation is sent to Anthropic. Use fictional households while learning.")
    print("\n".join(LIMITATIONS))
    try:
        while True:
            text = input("\nYou: ").strip()
            if text.lower() in ("/quit", "exit", "quit"):
                break
            if text == "/reset":
                agent = BenefitsAgent(model, policy=load_policy())
                print("Started a new conversation.")
            elif text:
                try:
                    print("\nAgent:", agent.reply(text))
                except Exception:
                    print("Request failed. Check API/model configuration; type /reset to retry.")
    except (EOFError, KeyboardInterrupt):
        print("\nSession ended.")


if __name__ == "__main__":
    main()
