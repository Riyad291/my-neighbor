"""Clearly labeled, deterministic demo; does not impersonate a live LLM."""
import json

SCENARIOS = [
    {"id": "family", "title": "A parent making ends meet", "label": "Food & family",
     "text": "I'm a 35-year-old single parent in Brooklyn, NY with two children, ages 4 and 8. I earn $2,000 a month in gross wages and pay $1,400 a month in rent. None of us has other income, a disability, or is pregnant. I need help with groceries and rent.",
     "query": "food groceries rent family",
     "answers": {"state": "NY", "n_adults": 1, "n_children": 2, "is_married": False, "rent": 1400,
                 "adults.0.age": 35, "adults.0.employment_income": 24000,
                 "children.0.age": 4, "children.1.age": 8}},
    {"id": "work", "title": "A change in employment", "label": "Cash & everyday bills",
     "text": "I'm 29, unmarried, and live alone in Queens, NY. I lost my job and now have no income from any source. My rent is $1,200 a month. I don't have a disability and I'm not pregnant. I need help with bills, groceries and subway fares.",
     "query": "cash bills food subway lost job",
     "answers": {"state": "NY", "n_adults": 1, "n_children": 0, "is_married": False, "rent": 1200,
                 "adults.0.age": 29, "adults.0.employment_income": 0}},
    {"id": "energy", "title": "Keeping the heat on", "label": "Energy & housing",
     "text": "I'm 67, unmarried, and live alone in the Bronx, NY. I receive $1,400 monthly in Social Security and no other income. I pay $900 monthly rent, don't have a disability and am not pregnant. I'm struggling with heating bills.",
     "query": "heating energy utilities bills",
     "answers": {"state": "NY", "n_adults": 1, "n_children": 0, "is_married": False, "rent": 900,
                 "adults.0.age": 67, "adults.0.employment_income": 0,
                 "adults.0.social_security": 16800}},
]


def scenario_answers(scenario):
    answers = scenario["answers"].copy()
    for group in ("adults", "children"):
        for i in range(answers["n_" + group]):
            for field in ("employment_income", "self_employment_income", "social_security"):
                answers.setdefault(f"{group}.{i}.{field}", 0)
            for field in ("is_disabled", "is_pregnant"):
                answers.setdefault(f"{group}.{i}.{field}", False)
    return answers


class GuidedDemoModel:
    def respond(self, messages, tools):
        latest = messages[-1]["content"]
        if isinstance(latest, list):
            results = [json.loads(item["content"]) for item in latest]
            if any(item.get("error") for item in results):
                text = "The screening couldn't finish. Your program links are still available; no eligibility result was confirmed."
            elif any("likely_eligible" in item for item in results):
                text = "The 2025 model run is complete. The separate screening panel shows its historical results and limitations. Current eligibility still needs confirmation with the program."
            elif any("status" in item for item in results):
                text = "Some household details are still unknown, so the calculator has not run. Choose a fictional sample household to try a complete demo."
            elif any("programs" in item and not item["programs"] for item in results):
                text = "I couldn't match that description in this small catalog. Try a topic such as food, rent, health, subway fares or heating. This guided demo matches keywords; live Claude mode supports open-ended conversation."
            else:
                text = "I've found programs related to these needs. Each card explains the next step and links to an official source. These are programs to explore, not confirmed eligibility.\n\nThis guided demo can load the sample households and search topics such as food, rent, health, transit or heating. Live Claude mode supports open-ended follow-up questions."
            return {"content": [{"type": "text", "text": text}]}
        scenario = next((item for item in SCENARIOS if item["text"] == latest), None)
        if scenario:
            return {"content": [
                {"type": "tool_use", "id": f"facts_{len(messages)}", "name": "update_household",
                 "input": {"updates": scenario_answers(scenario)}},
                {"type": "tool_use", "id": f"find_{len(messages)}", "name": "search_programs",
                 "input": {"query": scenario["query"]}},
            ]}
        if latest == "Run the historical screening.":
            return {"content": [{"type": "tool_use", "id": f"screen_{len(messages)}",
                                 "name": "screen_benefits", "input": {}}]}
        return {"content": [{"type": "tool_use", "id": f"find_{len(messages)}",
                             "name": "search_programs", "input": {"query": latest[:1000]}}]}
