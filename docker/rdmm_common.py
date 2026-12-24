"""Data split, plan parser, metrics and model loading shared by the RDMM scripts."""
import collections
import json
import os
import random
import re

DATA = os.environ.get("RDMM_DATA", "/data")
CATEGORIES = ["Follow", "Guide", "Count", "Meet", "Greet", "Describe", "Talk", "Find",
              "Locomotion", "Manipulation"]
SEED = 2025
N_TEST, N_DEV, N_SHOT = 40, 3, 2

# Keyword rules of the replication (the released file has no category labels).
# The rule whose keyword comes first in the instruction decides.
RULES = [
    ("Count", r"\bcount\b|how many|number of"),
    ("Greet", r"\bgreet|say hello|\bsalute|introduc\w+ yourself|say hi\b"),
    ("Meet", r"\bmeet\b|get to know|get acquainted"),
    ("Guide", r"\bguide|\bescort|\blead (?:them|him|her|the)\b|\baccompany"
              r"|take (?:them|him|her|the (?:person|man|woman))\b"),
    ("Follow", r"\bfollow"),
    ("Talk", r"\btell (?!me (?:what is the|the name|how))|\bsay\b|\banswer\b|\bspeak"),
    ("Describe", r"\bdescribe|what (?:is|are) the|which|what object|looks? like|identify"
                 r"|what the .* is|tell me"),
    ("Locomotion", r"^(?:please |can you |could you )*(?:go|navigate|move|drive)\b"),
    ("Find", r"\bfind|\blocate|\blook for|\bsearch"),
    ("Manipulation", r"\bbring|\btake|\bput|\bplace|\bgive|\bdeliver|\bget|\bgrasp|\bpour"
                     r"|\bcarry|\bmake|\bserve|\bstore|\bpick|\bhand|\bfetch|\bgrab|\bset\b"
                     r"|\bwant|\bprepare|\bopen|\bclose"),
]

ACTIONS = """Respond(request): Respond to user
Move_To(location): Move to a location
Pour_In(object): Pour object into a container
Search_Object(name, description): Search for an object
Search_Person(name, description): Search for a person
Pickup(): Pickup an object
Place_On(placement): Place picked up object on placement
Place_Next(object): Place picked up object next to object
Give_To(): Give an object to user
Open(object): Open a door
Close(object): Close a door
Vision_Ask(question): Ask VLM and return in Answer()
Answer(): Retrieve answer
Follow(): Follow a person
New_Request(): Take a new request
Count_Person(description): Count people and return in Answer()
Count_Object(name, description): Count object and return in Answer()
Ask_Name(): Ask name and return in Answer()
What_Time(): Retrieve time
What_Day(): Retrieve date
What_Tomorrow(): Retrieve tomorrow date"""
# Table II of the paper; the sentence around it is ours.
SYSTEM = ("You are Lucio, a household robot. Translate the instruction of the user into a plan: "
          "calls of the actions below, separated by ' | '. Answer with the plan only.\n" + ACTIONS)


# Training prompt of the adapter. We did not find it published: the adapter itself wrote
# this text (greedy, mean token probability 0.99) when started with "You are Lucio". Only
# the first sentence is uncertain, so several versions of it are compared (HEADS).
RECOVERED = (
    "You can only perform tasks using the following actions:\n"
    "\n"
    "Actions:\n"
    "Respond(request)     :  Respond to the user\n"
    "Move_To(location)    :  Move to a location\n"
    "Pour_In(object)      :  Pour object into a container\n"
    "Search_Object(name, description) :  Search for an object              No Name.: Search_object('','red')\n"
    "Search_Person(name, description) :  Search for a person               No Desc.: Search_person('shady','')\n"
    "Pickup()             :  Pickup an object\n"
    "Place_On(placement)  :  Place picked up object on placement\n"
    "Place_Next(object)   :  Place picked up object next to object\n"
    "Give_To()            :  Give the object to the user\n"
    "Open(object)         :  Open the door\n"
    "Close(object)        :  Close the door\n"
    "Vision_Ask(Question) :  Ask the vision system and return the answer at Vision_Ans\n"
    "Vision_Ans()         :  Get the answer from the vision system\n"
    "Follow()             :  Follow the person\n"
    "What_Time()          :  Tell the time\n"
    "What_Day()           :  Tell the day\n"
    "What_Tomorrow()      :  Tell the \n"
    "What_Day_Full()      :  Tell the date\n"
    "New_Request()        :  Listen to question from 2nd user and answer\n"
    "\n"
    "\n"
)
WHO = "You are Lucio a house hold robot whos participating in robocup 24"
AIM = "You are made to assist the user in their daily tasks."
HEADS = {
    "comma": f"{WHO}, {AIM[0].lower()}{AIM[1:]}\n\n",
    "stop_blank": f"{WHO}.\n\n{AIM}\n\n",
    "stop_line": f"{WHO}.\n{AIM}\n\n",
    "blank": f"{WHO}\n\n{AIM}\n\n",
    "line": f"{WHO}\n{AIM}\n\n",
    "none": "",
}


def recovered(head, start="<|begin_of_text|>"):
    return lambda x: f"{start}{HEADS[head]}{RECOVERED}### User request : {x}\n\n### Assistant :"


def add_memory(prompt, memory):
    """Insert facts about the robot after the first sentence of the default prompt."""
    return prompt.replace("daily tasks.\n\n", f"daily tasks. {memory}\n\n", 1)


def parse_plan(text):
    """Return [(function, (arguments...))] in canonical form."""
    calls = []
    for part in text.strip().split("|"):
        match = re.match(r"\W*([A-Za-z]\w*)\s*\((.*)\)?", part.strip(), re.S)
        if not match:
            if part.strip(" '\n"):
                calls.append(("?" + part.strip()[:40], ()))
            continue
        name = match.group(1).lower().replace("_", "")
        body = match.group(2).strip()
        body = body[:-1] if body.endswith(")") else body.rstrip("'").rstrip(")")
        args = re.split(r"['\"]\s*,\s*['\"]", body) if body else []
        args = tuple(" ".join(re.sub(r"[\W_]+", " ", a.lower()).split()) for a in args)
        if name in ("respond", "visionask"):
            args = ("<text>",)
        while args and not args[-1]:
            args = args[:-1]
        calls.append((name, args))
    return calls


def score(output, references):
    """Four agreement measures; any of the references may match."""
    got = parse_plan(output)
    refs = [parse_plan(r) for r in references]

    def silent(plan):
        return [c for c in plan if c[0] != "respond"]

    return {
        "plan": got in refs,
        "exact": any(output.strip() == r.strip() for r in references),
        "functions": [c[0] for c in got] in [[c[0] for c in r] for r in refs],
        "no_respond": silent(got) in [silent(r) for r in refs],
    }


def clean(text):
    """The first non-empty line of a completion, without special tokens."""
    text = re.split(r"<\|[a-z_]+\|>|###", text.strip())[0].strip()
    return text.split("\n")[0].strip()


def chat(messages):
    """Llama 3 chat format, as in the tokenizer_config.json of the adapter."""
    text = "<|begin_of_text|>"
    for role, content in messages:
        text += f"<|start_header_id|>{role}<|end_header_id|>\n\n{content.strip()}<|eot_id|>"
    return text + "<|start_header_id|>assistant<|end_header_id|>\n\n"


def few_shot(instruction, shots):
    messages = [("system", SYSTEM)]
    for item in shots:
        messages += [("user", item["input"]), ("assistant", item["references"][0])]
    return chat(messages + [("user", instruction)])


# Candidate prompt formats: instruction -> complete prompt string.
FORMATS = {
    "chat": lambda x: chat([("user", x)]),
    "chat_system": lambda x: chat([("system", SYSTEM), ("user", x)]),
    "question_answer": lambda x: f"<|begin_of_text|>### Question: {x}\n ### Answer:",
    "instruction_response": lambda x: ("<|begin_of_text|>### Instruction:\n" + x
                                       + "\n\n### Response:\n"),
    "input_output": lambda x: f"<|begin_of_text|>### Input:\n{x}\n\n### Output:\n",
    "raw": lambda x: f"<|begin_of_text|>{x}\n",
}
FORMATS.update({f"recovered_{head}": recovered(head) for head in HEADS})
FORMATS["recovered_comma_no_bos"] = recovered("comma", "")
FORMATS["recovered_stop_blank_no_bos"] = recovered("stop_blank", "")
DEFAULT_FORMAT = "recovered_comma_no_bos"


def categorise(item):
    calls = [c[0] for c in parse_plan(item["output"])]
    if set(calls) == {"respond"}:
        return "Question"
    if len(calls) <= 2:
        return "Simple"
    text = item["input"].lower()
    found = [(m.start(), i, name) for i, (name, rule) in enumerate(RULES)
             if (m := re.search(rule, text))]
    if found:
        return min(found)[2]
    return "Describe" if "visionask" in calls else "Manipulation"


def load_split():
    """Return test, dev, shots, extra, pools; each item: input, references, category."""
    with open(os.path.join(DATA, "train_dataset.json"), encoding="utf-8") as handle:
        rows = json.load(handle)["train"]
    merged = collections.OrderedDict()
    for row in rows:
        key = " ".join(row["input"].lower().split())
        entry = merged.setdefault(key, {"input": row["input"], "references": [],
                                        "category": categorise(row)})
        if row["output"] not in entry["references"]:
            entry["references"].append(row["output"])
    groups = collections.defaultdict(list)
    for entry in merged.values():
        groups[entry["category"]].append(entry)
    rng = random.Random(SEED)
    test, dev, shots, own_shots = [], [], [], {}
    for name in CATEGORIES:
        pick = rng.sample(groups[name], N_TEST + N_DEV + N_SHOT + 18)
        test += pick[:N_TEST]
        dev += pick[N_TEST:N_TEST + N_DEV]
        shots += pick[N_TEST + N_DEV:N_TEST + N_DEV + N_SHOT]
        own_shots[name] = pick[N_TEST + N_DEV:]
    rng.shuffle(shots)
    extra = groups["Simple"] + rng.sample(groups["Question"], 20)
    sizes = {k: len(v) for k, v in groups.items()}
    return test, dev, shots, own_shots, extra, sizes


def load_old_items(per_category=10):
    """Random items of dataset.json, the older generation with its own labels."""
    with open(os.path.join(DATA, "dataset.json"), encoding="utf-8") as handle:
        data = json.load(handle)
    rng = random.Random(SEED)
    return [{"input": r["input"], "references": [r["output"]], "category": name}
            for name, rows in data.items() for r in rng.sample(rows, min(per_category, len(rows)))]


def load_model(adapter=True):
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    source = os.path.join(DATA, "models")
    tokenizer = AutoTokenizer.from_pretrained(os.path.join(source, "adapter"))
    model = AutoModelForCausalLM.from_pretrained(os.path.join(source, "base"),
                                                 device_map={"": 0}, torch_dtype=torch.float16)
    if adapter:
        model = PeftModel.from_pretrained(model, os.path.join(source, "adapter"))
    model.eval()
    return model, tokenizer


def set_buffer(model, tokens):
    """Enlarge the buffer of the GPTQ kernel to batch size x prompt length."""
    from auto_gptq import exllama_set_max_input_length
    exllama_set_max_input_length(model.get_base_model(), tokens)


def generate(model, tokenizer, prompts, batch=8, max_new_tokens=220):
    """Greedy generation from complete prompt strings (special tokens written out)."""
    import torch
    stop = [tokenizer.eos_token_id, tokenizer.convert_tokens_to_ids("<|eot_id|>")]
    texts = []
    for start in range(0, len(prompts), batch):
        enc = tokenizer(prompts[start:start + batch], return_tensors="pt", padding=True,
                        add_special_tokens=False).to("cuda")
        with torch.no_grad():
            out = model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False,
                                 eos_token_id=stop, pad_token_id=tokenizer.pad_token_id)
        texts += tokenizer.batch_decode(out[:, enc["input_ids"].shape[1]:],
                                        skip_special_tokens=False)
    return texts
