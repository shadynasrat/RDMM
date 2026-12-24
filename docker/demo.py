"""Evaluate the released RDMM-8B adapter and its base model on a stand-in test set.

Outputs: $RDMM_OUT/results.json with every generated plan, and a summary on stdout.
The exit code tells if the plans are as expected (checks 1 and 2). With STRICT=1 it is 0
only if all checks are met, including the memory limit.
"""
import json
import os
import subprocess  # nosec B404
import sys
import time

import torch

import rdmm_common as rc

FORMAT = os.environ.get("RDMM_FORMAT", rc.DEFAULT_FORMAT)
OUT = os.environ.get("RDMM_OUT", "/out")
PAPER_RDMM = dict(zip(rc.CATEGORIES, [98, 82, 89, 100, 99.5, 84, 90.4, 92.33, 94, 93.6]))
PAPER_BASE = dict(zip(rc.CATEGORIES, [53.33, 29.2, 34.33, 72, 49.5, 30, 36.2, 47.33, 67, 22.8]))
MIN_RDMM, MIN_GAIN, MAX_GB = 82.3, 24.0, 9.35
EXAMPLES = [
    "give me the biggest cup from the dishwasher",
    "please say something about yourself",
    "Bring an apple juice from the kitchen to the person wearing black and tell him "
    "something about yourself",
    "Make me cereal in bowl and don't forget to pour the milk",
    "Who are you and what can you do?",
    "Who created you, and what is recent competition you've participated in?",
    "Guide the person wearing black t-shirt from the livingroom to the kitchen give him an "
    "apple, then introduce yourself and tell him about the competition you participated in",
]


def gpu_used_gb():
    text = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],  # nosec
                          check=True, capture_output=True, text=True).stdout
    return float(text.split()[0]) * 2**20 / 1e9


def evaluate(model, tokenizer, items, build, batch):
    started = time.time()
    order = sorted(range(len(items)), key=lambda i: len(items[i]["input"]))
    texts = rc.generate(model, tokenizer, [build(items[i]) for i in order], batch=batch)
    rows = [None] * len(items)
    for i, text in zip(order, texts):
        plan = rc.clean(text)
        rows[i] = dict(items[i], output=plan, **rc.score(plan, items[i]["references"]))
    return rows, time.time() - started


def table(rows, categories):
    result = {}
    for name in categories:
        part = [r for r in rows if r["category"] == name]
        result[name] = {k: 100 * sum(r[k] for r in part) / len(part)
                        for k in ("plan", "exact", "functions", "no_respond")}
        result[name]["n"] = len(part)
    return result


def mean(result, key):
    return sum(result[c][key] for c in rc.CATEGORIES) / len(rc.CATEGORIES)


def main():
    before = gpu_used_gb()
    test, _, shots, own_shots, extra, sizes = rc.load_split()
    old = rc.load_old_items()
    build = rc.FORMATS[FORMAT]
    print("[demo] prompt format:", FORMAT, "| items per category in the file:", sizes)
    model, tokenizer = rc.load_model()
    record = {"format": FORMAT}

    started, tokens = time.time(), 0
    record["examples"] = {}
    for text in EXAMPLES:
        plan = rc.clean(rc.generate(model, tokenizer, [build(text)], batch=1)[0])
        tokens += len(tokenizer(plan)["input_ids"])
        record["examples"][text] = plan
        print(f"[demo] {text}\n        -> {plan}")
    speed = tokens / (time.time() - started)
    memory = gpu_used_gb() - before
    record["memory_gb"], record["tokens_per_s"] = memory, speed
    record["torch_peak_gb"] = torch.cuda.max_memory_allocated() / 1e9
    print(f"[demo] batch size 1: GPU memory {memory:.2f} GB (tensors {record['torch_peak_gb']:.2f} GB), "
          f"{speed:.1f} tokens/s", flush=True)

    rc.set_buffer(model, 24576)
    record["rdmm"], used = evaluate(model, tokenizer, test, lambda x: build(x["input"]), 8)
    print(f"[demo] RDMM-8B, {len(test)} items, {used:.0f} s", flush=True)
    record["rdmm_extra"], _ = evaluate(model, tokenizer, extra, lambda x: build(x["input"]), 8)
    record["rdmm_old"], _ = evaluate(model, tokenizer, old, lambda x: build(x["input"]), 8)
    with model.disable_adapter():
        record["base"], used = evaluate(model, tokenizer, test,
                                        lambda x: rc.few_shot(x["input"], shots), 8)
        print(f"[demo] base model, 20 mixed examples, {used:.0f} s", flush=True)
        record["base_own"], used = evaluate(
            model, tokenizer, test,
            lambda x: rc.few_shot(x["input"], own_shots[x["category"]]), 8)
        print(f"[demo] base model, 20 examples of the same category, {used:.0f} s", flush=True)
        record["base_extra"], _ = evaluate(model, tokenizer, extra,
                                           lambda x: rc.few_shot(x["input"], shots), 8)

    with open(os.path.join(OUT, "results.json"), "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=1, ensure_ascii=False)

    rdmm, base, own = (table(record[k], rc.CATEGORIES) for k in ("rdmm", "base", "base_own"))
    print("[demo] plan accuracy in %, our items and metric (paper: its own, unpublished ones)")
    print(f"{'category':13s}{'RDMM':>7s}{'paper':>8s}{'base+20':>9s}{'paper':>8s}{'base+20 own':>13s}")
    for c in rc.CATEGORIES:
        print(f"{c:13s}{rdmm[c]['plan']:7.1f}{PAPER_RDMM[c]:8.2f}{base[c]['plan']:9.1f}"
              f"{PAPER_BASE[c]:8.2f}{own[c]['plan']:13.1f}")
    paper_rdmm = sum(PAPER_RDMM.values()) / 10
    paper_base = sum(PAPER_BASE.values()) / 10
    print(f"{'mean':13s}{mean(rdmm, 'plan'):7.1f}{paper_rdmm:8.2f}{mean(base, 'plan'):9.1f}"
          f"{paper_base:8.2f}{mean(own, 'plan'):13.1f}")
    for key in ("exact", "functions", "no_respond"):
        print(f"[demo] mean, metric {key}: RDMM {mean(rdmm, key):.1f}  base+20 {mean(base, key):.1f}"
              f"  base+20 own {mean(own, key):.1f}")
    print("[demo] outside the mean:", json.dumps(
        {k: table(record[k], ["Simple", "Question"]) for k in ("rdmm_extra", "base_extra")}))
    names = sorted({x["category"] for x in old})
    print("[demo] dataset.json (older action names): same functions / same calls without Respond:", {
        c: f"{v['functions']:.0f}/{v['no_respond']:.0f}"
        for c, v in table(record["rdmm_old"], names).items()})

    gain = mean(rdmm, "plan") - mean(base, "plan")
    checks = {f"RDMM {mean(rdmm, 'plan'):.1f} % >= {MIN_RDMM}": mean(rdmm, "plan") >= MIN_RDMM,
              f"gain {gain:.1f} points >= {MIN_GAIN}": gain >= MIN_GAIN,
              f"memory {memory:.2f} GB <= {MAX_GB}": memory <= MAX_GB}
    for text, passed in checks.items():
        print("[demo]", "ok  " if passed else "FAIL", text)
    plans_ok, all_ok = all(list(checks.values())[:2]), all(checks.values())
    print("[demo] all checks:", "PASS" if all_ok else "FAIL")
    print("[demo] plans (checks 1 and 2):", "PASS" if plans_ok else "FAIL")
    strict = os.environ.get("STRICT") == "1"
    return 0 if (all_ok if strict else plans_ok) else 1


if __name__ == "__main__":
    sys.exit(main())
