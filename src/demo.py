"""Guided demo: a rule-based interviewer used when no API key is configured.

It is not an LLM and does not pretend to be one. It asks one question at a
time, in the order the stopping policy chooses (the trained model when one
exists), and understands short answers to the question it just asked:
counts, ages, yes/no and money amounts. When an answer is vague it asks a
follow-up (for example "per month or per year?"). It keeps asking until no
answer is missing, then runs the calculator and summarises the result.

Like the live model, it only acts through the agent's tools, so every fact
still passes the same validation in src/interview.py.
"""
import json
import re

from .catalog import search_programs
from .pantries import find_borough, find_zip
from .questions import group_fields, missing_in, open_groups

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


PROGRAM_NAMES = {"snap": "SNAP food benefits", "medicaid": "Medicaid", "eitc": "the Earned Income Tax Credit",
                 "ctc": "the Child Tax Credit", "wic": "WIC", "tanf": "Cash Assistance",
                 "free_school_meals": "free school meals", "aca_ptc": "help paying for health insurance"}
CATALOG_QUERY = {"snap": "snap", "medicaid": "medical", "wic": "wic", "tanf": "cash"}


# ---------------------------------------------------------------- understanding answers
UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve "
                                    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}


def words_to_digits(text: str) -> str:
    """'two thousand five hundred' -> '2500', 'forty-two' -> '42'. Digits pass through."""
    out, total, current, active, gap, last = [], 0, 0, False, "", ""
    for token in re.findall(r"[a-z]+|[^a-z]+", text.lower()):
        if token in UNITS or token in TENS:
            current += UNITS.get(token, TENS.get(token, 0))
            active, gap, last = True, "", token
        elif active and token == "hundred":
            current, gap, last = max(current, 1) * 100, "", token
        elif active and token == "thousand":
            total, current, gap, last = total + max(current, 1) * 1000, 0, "", token
        elif active and (token.strip() in ("", "-") or (token == "and" and last in ("hundred", "thousand"))):
            gap += token
        else:
            if active:
                out.append(str(total + current) + gap)
            total, current, active, gap = 0, 0, False, ""
            out.append(token)
    if active:
        out.append(str(total + current) + gap)
    return "".join(out)


FOOD = re.compile(r"\b(food|grocer\w*|hungry|hunger|starving|eat|eating|pantr\w*|meals?|soup kitchens?)\b", re.I)
ASK_WHERE = ("What's your ZIP code? You can say the five digits one at a time, or just tell me your borough. "
             "I only use it to sort places by distance.")
PLACES = (("restroom", re.compile(r"\b(bathrooms?|restrooms?|toilets?|washrooms?)\b", re.I)),
          ("library", re.compile(r"\blibrar(y|ies)\b", re.I)),
          ("computers", re.compile(r"\b(computers?|wi-?fi|internet|print|printer|printing|laptops?)\b", re.I)))
PLACE_WORDS = {"library": ("libraries", "library"), "computers": ("places with free computers", "place"),
               "restroom": ("public restrooms", "restroom")}


def place_kind(text):
    """'library', 'computers' or 'restroom' if the person is asking for one, else None."""
    return next((kind for kind, pattern in PLACES if pattern.search(text or "")), None)


INTERVIEW_OFFER = ("If you'd like, I can also ask a few quick questions to estimate what you may qualify for, "
                   "like SNAP. Would you like that?")
# Used instead of the offer when eligibility estimates are turned off (NEIGHBOR_LOW_MEMORY=1).
NO_OFFER = "Tell me about anything else you need, like food, rent, health care, jobs or child care."
ELIGIBILITY_OFF = ("Eligibility estimates aren't available in this online version, but each card shows who the "
                   "program is for and links to the official page. Tell me about anything else you need.")
DECLINE = re.compile(r"not sure|don.?t know|no idea|rather not|prefer not|skip|pass\b|unsure")
NO = re.compile(r"\b(no|nope|nah|not|don.?t|doesn.?t|isn.?t|aren.?t|none|nobody|neither|never)\b|no one")
YES = re.compile(r"\b(yes|yeah|yep|yup|sure|correct|right|i do|we do|they do|(s)?he does|i am|we are|absolutely|definitely)\b")


def parse_yes_no(text):
    t = text.lower()
    yes, no = YES.search(t), NO.search(t)
    if yes and (not no or yes.start() < no.start()):
        return True
    if no:
        return False
    return None


def numbers(text):
    text = re.sub(r"\bno one\b", "nobody", text.lower())          # not the number one
    return [float(n.replace(",", "")) for n in re.findall(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", words_to_digits(text))]


def parse_count(text, adults=False):
    found = numbers(text)
    t = text.lower()
    if found:
        return int(found[0]) if found[0] == int(found[0]) else None
    if re.search(r"\b(no|none|zero|nobody|don.?t have|do not have)\b|no one", t):
        return 0
    if adults and re.search(r"\b(just|only) me\b|\bmyself\b|\balone\b", t) and " and " not in t:
        return 1
    return None


def parse_money(text):
    """-> (amount, times_per_year or None, hourly?) or None if no amount was heard."""
    t = words_to_digits(text.lower())
    match = re.search(r"(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*(k\b|thousand|grand)?", t)
    if not match:
        if re.search(r"\b(nothing|none|zero|no income|no money|not working|unemployed|retired|no job|no)\b|"
                     r"don.?t (work|have a job|get any)|do not work", t):
            return 0.0, None, False
        return None
    amount = float(match[1].replace(",", "") + (match[2] or ""))
    if match[3]:
        amount *= 1000
    if re.search(r"\bhour|hourly", t):
        return amount, None, True
    period = None
    if re.search(r"every (two|2) weeks|biweekly|bi-weekly|every other week", t):
        period = 26
    elif re.search(r"\bweek|weekly", t):
        period = 52
    elif re.search(r"\bmonth|monthly|\bmo\b", t):
        period = 12
    elif re.search(r"\byear|yearly|annual|annually", t):
        period = 1
    return amount, period, False


def parse_period(text):
    found = parse_money("1 " + text)
    return found[1] if found else None


# ---------------------------------------------------------------- talking about people
ORDINAL = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"]


def split(field):
    group, index, leaf = field.split(".")
    return group, int(index), leaf


def who(field, answers):
    """(subject, verb-do, verb-be, verb-have) for questions about one person."""
    group, i, _ = split(field)
    if group == "adults" and i == 0:
        return "you", "do", "are", "have"
    if group == "adults":
        return f"the {ORDINAL[i]} adult", "does", "is", "has"
    age = answers.get(f"children.{i}.age")
    same_age = [j for j in range(answers.get("n_children", 0)) if answers.get(f"children.{j}.age") == age]
    if age is not None and len(same_age) == 1:
        return (f"your {age}-year-old", "does", "is", "has")
    return f"your {ORDINAL[i]} child", "does", "is", "has"


ANYONE = {   # topic -> (question when several people, question when living alone, leaf)
    "self_employment": ("Does anyone in your home have self-employment or gig income, like freelancing or driving for an app?",
                        "Do you have any self-employment or gig income, like freelancing or driving for an app?"),
    "social_security": ("Does anyone in your home get Social Security?", "Do you get Social Security?"),
    "child_income": ("Do any of the children have income of their own, like a job or Social Security?",
                     "Does your child have income of their own, like a job or Social Security?"),
    "disability": ("Does anyone in your home have a disability?", "Do you have a disability?"),
    "pregnancy": ("Is anyone in your home pregnant?", "Are you pregnant?"),
}
INCOME_WORDS = {"employment_income": "earn from a job", "self_employment_income": "make from self-employment",
                "social_security": "get from Social Security"}


def money_question(field, answers):
    subject, do, _, _ = who(field, answers)
    leaf = split(field)[2]
    return (f"How much {do} {subject} {INCOME_WORDS[leaf]}, before taxes? "
            "You can say an amount per month or per year, or say none.")


# ---------------------------------------------------------------- the interviewer
def _join(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def spoken_list(programs, most=3):
    """Same-day help first, then programs you apply for; at most `most` names each."""
    today = [p["name"] for p in programs if p.get("speed") == "today"]
    later = [p["name"] for p in programs if p.get("speed") != "today"]
    if not today or not later:
        names = today or later
        more = len(names) - most
        return _join(names[:most]) + (f", plus {more} more on your screen" if more > 0 else "")
    text = f"Help you can get today: {_join(today[:most])}. Programs you apply for, which take longer: {_join(later[:most])}"
    more = len(programs) - min(len(today), most) - min(len(later), most)
    return text + (f", plus {more} more on your screen" if more > 0 else "")


class GuidedDemoModel:
    def __init__(self, eligibility=True):
        # eligibility=False: never offer the eligibility questions (hosts without memory for PolicyEngine).
        self.eligibility = eligibility
        self.offer = INTERVIEW_OFFER if eligibility else NO_OFFER
        self.answers, self.stopping = {}, {}
        self.pending = None          # what the last question was about
        self.locked = None           # topic being worked through after a "yes"
        self.skipped = set()         # topics the person declined
        self.mentioned = set()       # programs already called "promising"
        self.started = False
        self.turns = 0
        self.prefix = ""
        self.final = None            # screening result waiting to be announced
        self.summarized = None       # answers at the last summary (re-screen if they change)
        self.last_query = ""         # last program search, to notice food needs
        self.food_shown = False      # nearby food sites already listed
        self.wanted_place = None     # 'library', 'computers' or 'restroom' to offer after a search

    # ----- tool helpers
    def _call(self, name, arguments, n):
        return {"type": "tool_use", "id": f"{name}_{n}", "name": name, "input": arguments}

    def _say(self, text):
        return {"content": [{"type": "text", "text": text}]}

    def _tools(self, *calls):
        return {"content": list(calls)}

    def _search(self, query, n):
        self.last_query = query
        return self._call("search_programs", {"query": query}, n)

    def _food(self, latest, n):
        """Look up food sites if the text names a ZIP code or borough, else None."""
        zip_code = find_zip(latest)
        borough = None if zip_code else find_borough(latest)
        if not (zip_code or borough):
            return None
        calls = [self._call("find_food_nearby", {"zip_code": zip_code} if zip_code else {"borough": borough}, n)]
        if self.pending is None and not self.food_shown:
            self.started = True
            calls.append(self._search(latest[:1000], n))
        self.pending = None
        return self._tools(*calls)

    def _food_offer_reply(self, text, n):
        """Answer to 'want places near you?' or 'what's your ZIP code?'"""
        kind = self.pending["kind"]
        answer = parse_yes_no(text)
        if kind == "food_offer" and answer is True:
            self.pending = {"kind": "food_where", "topic": None}
            return self._say(ASK_WHERE)
        if kind == "food_where" and re.search(r"not sure|don.?t know|no idea|unsure", text.lower()):
            return self._say("That's okay. Which borough are you in, like Brooklyn, the Bronx or Queens?")
        if answer is False or DECLINE.search(text.lower()):
            self.pending = {"kind": "offer", "topic": None}
            return self._say("Okay. Each card shows who the program is for. " + self.offer)
        if kind == "food_where" and not FOOD.search(text) and len(text.split()) < 8:
            return self._say("I didn't catch a New York City ZIP code. " + ASK_WHERE)
        self.pending = None
        return self._tools(self._search(text[:1000], n))

    def _place(self, latest, want, n):
        """Look up nearby libraries, computers or restrooms if the text names a ZIP code or borough."""
        zip_code = find_zip(latest)
        borough = None if zip_code else find_borough(latest)
        if not (zip_code or borough):
            return None
        where = {"zip_code": zip_code} if zip_code else {"borough": borough}
        calls = [self._call("find_places_nearby", {"kind": want, **where}, n)]
        if self.pending is None and want != "restroom":
            self.started = True
            calls.append(self._search(latest[:1000], n))
        self.pending, self.wanted_place = None, None
        return self._tools(*calls)

    def _place_where_reply(self, text, n):
        """Answer to 'what's your ZIP code?' after asking about a library, computers or a restroom."""
        if re.search(r"not sure|don.?t know|no idea|unsure", text.lower()):
            return self._say("That's okay. Which borough are you in, like Brooklyn, the Bronx or Queens?")
        if parse_yes_no(text) is False or DECLINE.search(text.lower()):
            self.pending = {"kind": "offer", "topic": None}
            return self._say("Okay. " + self.offer)
        if len(text.split()) < 8 and not place_kind(text):
            return self._say("I didn't catch a New York City ZIP code. " + ASK_WHERE)
        self.pending = None
        return self._tools(self._search(text[:1000], n))

    def _place_reply(self, nearby, search):
        places = nearby["places"]
        plural, single = PLACE_WORDS[nearby["kind"]]
        if not places:
            self.pending = {"kind": "offer", "topic": None}
            return self._say(f"I couldn't find {plural} near there. You can call 311 for help. " + self.offer)
        first = places[0]
        at = f" at {first['address'].split(',')[0]}" if first["address"] else ""
        today = first["today"][0].lower() + first["today"][1:]
        text = (f"The closest {single} is {first['name']}{at}, about {first['distance_miles']} miles away. "
                f"Its hours {today.replace('today:', 'today are')}. " if today.startswith("today:") else
                f"The closest {single} is {first['name']}{at}, about {first['distance_miles']} miles away. ")
        text += (f"I've put {len(places)} {plural} on your screen with hours and directions. "
                 "Hours can change, so check before you go.")
        if search and search.get("programs"):
            text += " I've also added programs that may help."
        if self.summarized is not None:
            self.pending = None
            return self._say(text)
        self.pending = {"kind": "offer", "topic": None}
        return self._say(text + " " + self.offer)

    # ----- choosing and wording the next question
    def _topic(self):
        if self.locked and missing_in(self.locked, self.answers):
            return self.locked
        self.locked = None
        preferred = self.stopping.get("next_topic")
        topics = [t for t in open_groups(self.answers) if t not in self.skipped]
        if preferred in topics:
            return preferred
        return topics[0] if topics else None

    def _question(self):
        """Set self.pending and return the question text, or None if nothing can be asked."""
        topic = self._topic()
        a = self.answers
        if topic is None:
            self.pending = None
            return None
        missing = missing_in(topic, a)
        alone = a.get("n_adults") == 1 and a.get("n_children") == 0
        if topic == "household":
            if "n_adults" in missing:
                self.pending = {"kind": "count", "topic": topic, "field": "n_adults"}
                return "How many adults, aged 19 or older, live in your home, including you?"
            self.pending = {"kind": "count", "topic": topic, "field": "n_children"}
            return "And how many children under 19 live with you?"
        if topic == "adult_ages":
            field = missing[0]
            subject, _, be, _ = who(field, a)
            self.pending = {"kind": "age", "topic": topic, "field": field}
            return f"How old {'are you' if subject == 'you' else be + ' ' + subject}?"
        if topic == "child_ages":
            self.pending = {"kind": "ages", "topic": topic, "fields": missing}
            if len(missing) == 1 and a.get("n_children") == 1:
                return "How old is your child?"
            return "How old are the children? You can list their ages."
        if topic == "married":
            self.pending = {"kind": "married", "topic": topic}
            if a.get("n_adults") == 1:
                return "Do you have a husband or wife who lives with you?"
            return "Are two of the adults in your home married to each other?"
        if topic == "wages":
            self.pending = {"kind": "money", "topic": topic, "field": missing[0]}
            return money_question(missing[0], a)
        if topic == "rent":
            self.pending = {"kind": "rent", "topic": topic}
            return "How much rent does your household pay each month? Say none if you don't pay rent."
        # "Does anyone...?" topics: ask once for everyone, then person by person after a yes.
        if self.locked != topic:
            self.pending = {"kind": "anyone", "topic": topic}
            several, single = ANYONE[topic]
            if topic == "child_income":
                return several if a.get("n_children", 0) > 1 else single
            return single if alone else several
        field = missing[0]
        if field.endswith(("is_disabled", "is_pregnant")):
            subject, _, be, have = who(field, a)
            self.pending = {"kind": "flag", "topic": topic, "field": field}
            if field.endswith("is_disabled"):
                return f"{'Do you' if subject == 'you' else 'Does ' + subject} have a disability?"
            return f"{'Are you' if subject == 'you' else be.capitalize() + ' ' + subject} pregnant?"
        self.pending = {"kind": "money", "topic": topic, "field": field}
        return money_question(field, a)

    def _promising(self):
        estimate = self.stopping.get("estimate") or {}
        new = [p for p, value in estimate.items() if value >= 0.8 and p not in self.mentioned]
        if not new or not any(k.endswith("employment_income") for k in self.answers):
            return ""     # wait until some income is known: earlier guesses are noise
        self.mentioned.update(new)
        names = [PROGRAM_NAMES[p] for p in new]
        listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        return f"From what you've told me so far, {listed} {'looks' if len(names) == 1 else 'look'} promising. "

    def _next(self, lead=""):
        question = self._question()
        if question is None:
            if self.skipped:
                return self._say(lead + "That's all I can ask for now. Without the answers you skipped I can't run "
                                 "the calculator, but the programs on your screen are still worth exploring.")
            return self._say(lead + "I have everything I need.")
        return self._say(lead + self._promising() + question)

    # ----- understanding the answer to the pending question
    def _interpret(self, text):
        """-> ("update", {...}) | ("say", text) | ("search", query)."""
        p, a = self.pending, self.answers
        kind = p["kind"]
        if kind == "offer":
            answer = parse_yes_no(text)
            if answer is True and not self.eligibility:
                self.pending = None
                return "say", ELIGIBILITY_OFF
            if answer is True:
                return "start", None
            if answer is False or DECLINE.search(text.lower()):
                self.pending = None
                return "say", ("No problem. Each card shows who the program is for. Tell me about anything else "
                               "you need, like food, rent, health care, jobs, child care or free things to do.")
            return "new_search", text[:1000]
        if DECLINE.search(text.lower()) and kind != "period":
            self.skipped.add(p["topic"])
            self.locked = None
            return "skip", None
        if kind == "count":
            n = parse_count(text, adults=p["field"] == "n_adults")
            if n is not None:
                return "update", {p["field"]: n}
        elif kind == "age":
            found = numbers(text)
            if found:
                return "update", {p["field"]: int(found[0])}
        elif kind == "ages":
            found = [int(n) for n in numbers(text) if n <= 120]
            if len(found) == len(p["fields"]):
                return "update", dict(zip(p["fields"], found))
            if found:
                return "say", (f"I heard {len(found)} age{'s' if len(found) != 1 else ''}, but there "
                               f"{'is' if len(p['fields']) == 1 else 'are'} {len(p['fields'])} "
                               f"{'child' if len(p['fields']) == 1 else 'children'} to go. Could you say each child's age?")
        elif kind == "married":
            answer = parse_yes_no(text)
            if answer is False:
                return "update", {"is_married": False}
            if answer is True and a.get("n_adults") == 1:
                self.pending = {"kind": "count", "topic": "household", "field": "n_adults"}
                return "say", ("Then there are at least two adults in your home. "
                               "How many adults, aged 19 or older, live there, including you?")
            if answer is True:
                return "update", {"is_married": True}
        elif kind == "anyone":
            answer = parse_yes_no(text)
            people = missing_in(p["topic"], a)
            if answer is False:
                return "update", {f: (False if f.endswith(("is_disabled", "is_pregnant")) else 0) for f in people}
            if answer is True:
                self.locked = p["topic"]
                updates = {}
                if p["topic"] == "pregnancy":   # nobody asks whether a toddler is pregnant
                    updates = {f: False for f in people
                               if f.startswith("children") and a.get(f.replace("is_pregnant", "age"), 99) < 10}
                    people = [f for f in people if f not in updates]
                if len(people) == 1 and people[0].endswith(("is_disabled", "is_pregnant")):
                    updates[people[0]] = True
                return ("update", updates) if updates else ("next", None)
        elif kind == "flag":
            answer = parse_yes_no(text)
            if answer is not None:
                return "update", {p["field"]: answer}
        elif kind in ("money", "rent"):
            found = parse_money(text)
            if found is not None:
                amount, per_year, hourly = found
                if kind == "rent":
                    monthly = amount / 12 if per_year == 1 else amount * (per_year or 12) / 12
                    return "update", {"rent": round(monthly, 2)}
                if amount == 0:
                    return "update", {p["field"]: 0}
                if hourly:
                    self.pending = {"kind": "hours", "topic": p["topic"], "field": p["field"], "rate": amount}
                    return "say", "About how many hours a week is that?"
                if per_year:
                    return "update", {p["field"]: round(amount * per_year, 2)}
                self.pending = {"kind": "period", "topic": p["topic"], "field": p["field"], "amount": amount}
                return "say", f"Is that ${amount:,.0f} per month, or per year?"
        elif kind == "period":
            per_year = parse_period(text)
            if per_year:
                return "update", {p["field"]: round(p["amount"] * per_year, 2)}
            return "say", "Sorry, was that per month, or per year?"
        elif kind == "hours":
            found = numbers(text)
            if found:
                return "update", {p["field"]: round(p["rate"] * found[0] * 52, 2)}
        # Not an answer. If it names a different need, switch to it; answers so far are kept.
        if search_programs(text[:1000]):
            self.locked = None
            return "new_search", text[:1000]
        return "say", "Sorry, I didn't catch that. " + self._repeat()

    def _repeat(self):
        pending = self.pending
        question = self._question()
        if pending and pending["kind"] in ("period", "hours"):
            self.pending = pending
            return "Was that per month, or per year?" if pending["kind"] == "period" else "About how many hours a week?"
        return question or ""

    # ----- the Model interface used by BenefitsAgent
    def respond(self, messages, tools):
        latest = messages[-1]["content"]
        n = len(messages)
        if isinstance(latest, list):
            return self._after_tools([json.loads(item["content"]) for item in latest], n)

        scenario = next((item for item in SCENARIOS if item["text"] == latest), None)
        if scenario:
            self.started = True
            return self._tools(self._call("update_household", {"updates": scenario_answers(scenario)}, n),
                               self._call("search_programs", {"query": scenario["query"]}, n))
        if latest == "Run the historical screening.":
            return self._tools(self._call("screen_benefits", {}, n))
        kind = self.pending["kind"] if self.pending else None
        if kind in (None, "offer", "food_offer", "food_where", "place_where") and not FOOD.search(latest):
            # A library, computers or a restroom: nearby places once there's a ZIP code or borough.
            want = place_kind(latest) or (self.pending["place"] if kind == "place_where" else None)
            if want:
                found = self._place(latest, want, n)
                if found:
                    return found
                if kind == "place_where":
                    return self._place_where_reply(latest, n)
                if want == "restroom":
                    self.pending = {"kind": "place_where", "topic": None, "place": want}
                    return self._say("I can find public restrooms near you. " + ASK_WHERE)
                self.wanted_place = want
        if kind in (None, "offer", "food_offer", "food_where"):
            # A ZIP code or borough while not interviewing: food sites nearby.
            food = self._food(latest, n) if (kind in ("food_offer", "food_where") or FOOD.search(latest)) else None
            if food:
                return food
            if kind in ("food_offer", "food_where"):
                return self._food_offer_reply(latest, n)
        if self.pending is None:
            # Not interviewing: find programs. Personal questions only if the person opts in.
            self.started = True
            return self._tools(self._search(latest[:1000], n))
        action, value = self._interpret(latest)
        if action == "start":
            self.pending, self.prefix = None, "Great. I'll ask one question at a time, and you can skip any of them. "
            return self._tools(self._call("get_state", {}, n))
        if action == "new_search":
            self.pending = None
            return self._tools(self._search(value, n))
        if action == "update":
            return self._tools(self._call("update_household", {"updates": value}, n))
        if action == "search":
            self.prefix = "I've added programs about that to your screen. "
            return self._tools(self._search(value, n))
        if action == "skip":
            return self._next("That's okay, we can skip that. ")
        if action == "next":
            return self._next("Okay. ")
        return self._say(value)

    def _after_tools(self, results, n):
        for item in results:
            if "answers" in item and "missing" in item:
                self.answers, self.stopping = item["answers"], item.get("stopping", {})
        errors = [item["error"] for item in results if item.get("error")]
        screen = next((item for item in results if "likely_eligible" in item), None)
        search = next((item for item in results if "screened" in item), None)

        food = next((item for item in results if "places" in item and "kind" not in item), None)
        nearby = next((item for item in results if "places" in item and "kind" in item), None)
        if any("nearby places" in e for e in errors):
            self.pending = {"kind": "offer", "topic": None}
            return self._say("I couldn't reach the city's list of places just now. You can call 311 for help. "
                             + self.offer)
        if nearby:
            return self._place_reply(nearby, search)
        if any("food site list" in e for e in errors):
            self.pending = {"kind": "offer", "topic": None}
            return self._say("I couldn't reach the city's food site list just now. You can call 311, or open the "
                             "Food Help NYC map at finder.nyc.gov/foodhelp. " + self.offer)
        if food:
            return self._food_reply(food, search)
        if errors:
            if any("screening" in e.lower() for e in errors):
                return self._say("The calculator couldn't finish just now. Your program links are still on screen; "
                                 "no eligibility result was confirmed.")
            return self._say("Sorry, that didn't fit with what you told me earlier. " + self._repeat())
        if screen:
            self.final = screen
            shown = {p["id"] for p in (search or {}).get("programs", [])}
            query = " ".join(CATALOG_QUERY[p] for p in screen["likely_eligible"] if p in CATALOG_QUERY)
            if query and not shown:
                return self._tools(self._call("search_programs", {"query": query}, n))
            return self._summary()
        if self.final is not None and search:
            return self._summary()
        if any(item.get("status") == "needs_information" for item in results):
            return self._next("A few answers are still missing. ")

        state = next((item for item in results if "answers" in item and "missing" in item), None)
        if state is not None and not state["missing"] and self.answers != self.summarized:
            self.pending = None
            return self._tools(self._call("screen_benefits", {}, n))
        if self.summarized is not None and not open_groups(self.answers):
            names = [p["name"] for p in (search or {}).get("programs", [])]
            found = ("I've added " + ", ".join(names) + " to your screen. ") if names else \
                "I couldn't match that to another program in this small catalog. "
            return self._say(found + "Is there anything else I can help you find?")

        lead, self.prefix = self.prefix, ""
        if search and not lead and not self.pending:
            names = [p["name"] for p in search["programs"]]
            if not names:
                return self._say("I couldn't match that to a program yet. Try asking about food, rent, health care, "
                                 "bills, jobs, child care, transit or free things to do.")
            listed = spoken_list(search["programs"])
            found = f"I found {len(names)} program{'s' if len(names) != 1 else ''} that may help"
            found += (". " if listed.startswith("Help you can get today") else ": ") + listed
            if self.wanted_place:
                plural = PLACE_WORDS[self.wanted_place][0]
                self.pending = {"kind": "place_where", "topic": None, "place": self.wanted_place}
                self.wanted_place = None
                return self._say(f"{found}. If you'd like, tell me your ZIP code or borough and I'll find "
                                 f"{plural} near you.")
            if FOOD.search(self.last_query) and not self.food_shown:
                self.pending = {"kind": "food_offer", "topic": None}
                return self._say(f"{found}. If you need food today, tell me your ZIP code or borough and I'll "
                                 "find food pantries and soup kitchens near you.")
            self.pending = {"kind": "offer", "topic": None}
            more = ("If you'd like, I can also ask a few quick questions to estimate what you may "
                    "qualify for. Would you like that?") if self.eligibility else NO_OFFER
            return self._say(f"{found}. "
                             "Each card shows who it's for, so you can check without sharing personal details. "
                             + more)
        elif not lead and self.pending:
            self.turns += 1
            lead = ("Got it. ", "Thanks. ", "Okay. ", "Thank you. ")[self.turns % 4]
        return self._next(lead)

    def _food_reply(self, food, search):
        self.food_shown = True
        places = food["places"]
        if not places:
            self.pending = {"kind": "offer", "topic": None}
            return self._say("I couldn't find food sites near there. Call 311 for help finding food today. "
                             + self.offer)
        first = places[0]
        def said(place):
            status = place["today"][0].lower() + place["today"][1:]
            return f"{place['name']} at {place['address'].split(',')[0]}, {status}"
        if food["open_now"]:
            text = f"Here's food near you: {said(first)}."
            if len(places) > 1 and places[1]["today"].startswith(("Open now", "Opens today")):
                text += f" Also {said(places[1])}."
        else:
            text = f"Nothing near you is open right now. The soonest is {said(first)}. For help tonight, call 311."
        text += (f" I've put {len(places)} places on your screen with hours, phone numbers and directions. "
                 "Hours can change, so call ahead.")
        if search and search.get("programs"):
            text += " I've also added programs like SNAP that can help with groceries every month."
        if self.summarized is not None:
            self.pending = None
            return self._say(text)
        self.pending = {"kind": "offer", "topic": None}
        return self._say(text + " " + self.offer)

    def _summary(self):
        result, self.final = self.final, None
        self.summarized, self.pending = dict(self.answers), None
        likely = [PROGRAM_NAMES.get(p, p) for p in result.get("likely_eligible", [])]
        if likely:
            listed = likely[0] if len(likely) == 1 else ", ".join(likely[:-1]) + " and " + likely[-1]
            text = (f"Thanks, that's everything I need. Using 2025 rules, you may qualify for {listed}. "
                    "I couldn't confirm the others, so they may still be worth applying for.")
        else:
            text = ("Thanks, that's everything I need. The 2025 calculator couldn't confirm any programs, "
                    "but that doesn't mean you don't qualify. It may still be worth applying.")
        return self._say(text + " The official links are on your screen, and each agency makes the final decision.")
