"""Find the prompt format of the released adapter (development split only)."""
import json
import os

import torch

import rdmm_common as rc


def loss_of(model, tokenizer, prompt, answer):
    """Mean loss per token of the prompt and of the answer."""
    head = tokenizer(prompt, add_special_tokens=False)["input_ids"]
    ids = head + tokenizer(answer, add_special_tokens=False)["input_ids"]
    with torch.no_grad():
        logits = model(torch.tensor([ids], device="cuda")).logits[0, :-1].float()
    loss = torch.nn.functional.cross_entropy(logits, torch.tensor(ids[1:], device="cuda"),
                                             reduction="none")
    return loss[:len(head) - 1].mean().item(), loss[len(head) - 1:].mean().item()


def main():
    model, tokenizer = rc.load_model()
    rc.set_buffer(model, 8192)
    dev = rc.load_split()[1]
    record = {"free": {}, "formats": {}}
    starts = {"bos": "<|begin_of_text|>", "bos x 64": "<|begin_of_text|>" * 64,
              "chat system": "<|begin_of_text|><|start_header_id|>system<|end_header_id|>\n\n",
              "chat user": "<|begin_of_text|><|start_header_id|>user<|end_header_id|>\n\n",
              "hash": "###", "name": "<|begin_of_text|>You are Lucio"}
    for name, start in starts.items():
        text = rc.generate(model, tokenizer, [start], max_new_tokens=500)[0]
        record["free"][name] = text
        print(f"=== free generation from {name}\n{text}\n", flush=True)
    for name, build in rc.FORMATS.items():
        prompts = [build(item["input"]) for item in dev]
        losses = [loss_of(model, tokenizer, p, (" " if p.endswith(":") else "")
                          + item["references"][0]) for p, item in zip(prompts, dev)]
        texts = [rc.clean(t) for t in rc.generate(model, tokenizer, prompts, batch=15)]
        hits = [rc.score(t, item["references"]) for t, item in zip(texts, dev)]
        result = {"prompt_loss": sum(a for a, _ in losses) / len(dev),
                  "answer_loss": sum(b for _, b in losses) / len(dev)}
        result.update({k: sum(h[k] for h in hits) for k in hits[0]})
        record["formats"][name] = dict(result, texts=texts)
        print(name, {k: round(v, 3) for k, v in result.items()}, "of", len(dev), flush=True)
        for text in texts[:4]:
            print("   ", text[:200])
    with open(os.path.join(os.environ.get("RDMM_OUT", "/out"), "probe.json"), "w",
              encoding="utf-8") as handle:
        json.dump(record, handle, indent=1)


if __name__ == "__main__":
    main()
