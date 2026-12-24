---
venue: IROS
year: 2025
repo: shadynasrat__RDMM
url: https://github.com/shadynasrat/RDMM
commit: 013a5d3
paper: "RDMM: Enhancing Household Robotics with On-Device Contextual Memory and Decision Making"
languages: none in the repository (project page and PDF); replication scripts in Python
ros: none
upstream_docker: none
replication_files: Dockerfile, docker/fetch_models.sh, docker/rdmm_common.py, docker/probe_format.py, docker/plan.py, docker/demo.py
base_image: python:3.10-slim-bookworm
gpu_required: "yes"
data: "downloaded 7.1 GB from Hugging Face: released LoRA adapter (1.34 GB), the 4-bit base model it names (5.74 GB), train_dataset.json and dataset.json"
demo: "RDMM-8B (released adapter, inference only) writes plans for 400 household instructions from the authors' dataset file, compared with the base model given 20 examples"
run_command: "docker build -t rdmm:demo . && ./docker/fetch_models.sh <data> && docker run --rm --gpus all -v <data>:/data:ro -v <out>:/out rdmm:demo"
result: partial
result_detail: "demo FAIL on 1 of 3 checks: plan accuracy RDMM-8B 88.5 % (second sample 86.8 %), base model with 20 examples 52.2 % (38.5 %), on our own items and metric (paper's unpublished test: 92.28 and 44.17 % for the same 10 categories); GPU memory 9.71 GB, our limit 9.35 (paper text 8.5, Fig. 5 9.8)"
fixes: "no code upstream: inference and evaluation written from scratch; the unpublished training prompt was recovered from the adapter itself (usual chat prompts give 0/30 correct plans, the recovered one 29/30); library versions of July 2024 pinned; buffer of the GPTQ kernel enlarged for batches; stand-in test set and metric"
image_size: 5.78 GB
build_minutes: 18
work_minutes: 100
date: "2026-12-24"
---

## Summary

RDMM turns a household instruction into a plan such as
`Respond('got it') | Move_To('kitchen') | Search_Person('Emma', '') | Follow()`. The GitHub repository has no
code, but the authors released the RDMM-8B LoRA adapter and dataset files on Hugging Face (`shadyy/RDMM`,
`shadyy/ROBOCUP_24`). We ran the adapter on its base model, inference only, on instructions of the released dataset.

- The adapter works, but only with its training prompt, which is published nowhere. With ordinary chat or
  question/answer prompts it gives 0 correct plans of 30. The adapter has memorised that prompt and writes it out
  when started with "You are Lucio"; with the recovered text it gives 29 of 30.
- Plan accuracy with **our** test items and **our** metric: RDMM-8B 88.5 and 86.8 % on two
  samples of 400 items, base model with 20 examples 52.2 and 38.5 %. The paper reports 92.28 and 44.17 % for the same
  ten categories on its own test.
- GPU memory at batch size 1 was 9.71 GB, above our limit of 9.35 GB (paper text 8.5 GB, paper Fig. 5 9.8), so the
  demo prints **FAIL** for this check. The limit was not changed.
- With one more sentence in the prompt (who built the robot), the adapter also answers questions about itself much as in
  Fig. 3 of the paper.
- The paper's benchmark items and scoring rule are not public, so its 92.98 % and 44.34 % cannot be checked: **partial**.

## Repository

- `docs/` (project page, paper PDF, charts), README, licence. Six commits, one branch, no code. The roadmap lists the
  inference code and the models as open; issue #1 (open, no reply) asks for the code and the integration with ROS 2.
- Hugging Face `shadyy/RDMM` @ 66a2a05 (MIT, not gated): adapter, tokenizer, trainer state, `dataset.json`,
  `train_dataset.json`, and the benchmark table per task. `shadyy/ROBOCUP_24`: `train_dataset.json` only.
- Searched for the benchmark set and scoring rule without finding them: paper (text and page images), project page and
  its charts, Hugging Face file history and discussions, the author's other repositories and models. The training prompt
  was searched for in the same places (also the six older versions of the model card, the dataset card, the chat template and arXiv v1): it is not there. The follow-up paper in
  `shadynasrat/Dynamic-RDMM` scores by "exact match between predicted output and ground truth action sequence" on
  held-out samples; it does not say that this paper did the same. `D-RDMM` is empty.

### Which base model

The model card names `meta-llama/Llama-3.1-8B-Instruct` (gated, not used). The evidence points to
`astronomer/Llama-3-8B-Instruct-GPTQ-4-Bit`, which we used (@ 82ea696, not gated, Llama 3 licence):
`adapter_config.json` names it; the output folder in `training_args.bin` is
`Llama-3-8B-Instruct-GPTQ-4-Bit-ROBOCUP24-GPSR-2024-07-19-08-36` (read with `pickletools`, not unpickled), four days
before Llama 3.1 was released; the first version of the model card (2025-03-27, commit 78c801a) gives it as `base_model`; the paper says Llama3-8B with GPTQ 4 bit; the chat template of the adapter's tokenizer
is the base model's.

### What the training files say

From `trainer_state.json` and `training_args.bin`: 1000 steps, batch size 1, no gradient accumulation, learning
rate 2.5e-5 (steps and rate as in the paper), epoch 0.146. So 1000 examples were seen, from a set of about 6,841. The
floating-point count (2.645e15) is exactly 1000 steps of 512 tokens. The paper gives 27,514 examples for the dataset;
the released files have 27,517 (`dataset.json`) and 19,721 (`train_dataset.json`). None has 6,841, so the
training set itself is not identified.

- `train_dataset.json` uses the action names of the paper's Table II (`Move_To`, `Count_Object`, `Answer`), and the
  adapter writes this form. `dataset.json` is an older form (`Move_to`, `Vision_Ans`, `Give_to('user')`).
- The two are not independent: with names, places, objects and attributes masked, 15,928 of the 27,517 instructions of
  `dataset.json` have a template that is also in `train_dataset.json`. Neither can be called held out.

## Steps

1. Read the paper and the Hugging Face files, checked the SHA-256 of both weight files against Hugging Face.
2. Wrote the following plan before the first run of the model (copied unchanged):

   > Test set (stand-in; the paper's benchmark set and scoring rule are not published):
   > items of the released train_dataset.json that contain at least one robot action,
   > assigned by docker/rdmm_common.py (keyword rules of ours) to the paper's categories.
   > Seed 2025: 40 items per category for Follow, Guide, Count, Meet, Greet, Describe, Talk,
   > Find, Locomotion, Manipulation (400 items). "Simple" has only 5 items: all are run,
   > reported apart, not in the mean. 3 further items per category (30) form the
   > development split, used only to choose the prompt format. 20 further items are the
   > few-shot examples. The three groups are disjoint, one item per distinct instruction.
   >
   > Primary metric (plan accuracy): the generated plan has the same sequence of calls as
   > the reference, with the same arguments; case, underscores, quotes, punctuation
   > and spaces are ignored; the text inside Respond() and Vision_Ask() is
   > ignored (the call must be there). Where the file gives several plans for the same
   > instruction, any of them counts. Reported beside it: exact string match, sequence
   > of functions only, and the primary metric with Respond calls dropped.
   >
   > Prompt format: the authors do not publish it. Candidates are compared on the
   > development split; the one with the highest plan accuracy is used (tie: lowest loss
   > of the reference plan). Free generation from the empty prompt is tried first, to see
   > whether the adapter reproduces its own training prompt; what it shows is added as a
   > candidate.
   >
   > PASS needs all of:
   >  1. RDMM-8B, no examples: mean plan accuracy over the 10 categories >= 82.3 %
   >     (paper: mean of the same 10 categories 92.28 %, minus 10 points);
   >  2. RDMM-8B minus base model with 20 examples >= 24.0 points (half of the paper's
   >     48.11 over the same 10 categories); the 20 examples are 2 per category, the same for all items;
   >  3. peak GPU memory of the process at batch size 1 <= 9.35 GB (paper 8.5 GB + 10 %).
   > Even a PASS cannot give "success": test set and metric are stand-ins.
   >
   > Informational, outside the criterion: base model with 20 examples of the item's own
   > category; 10 items per category of dataset.json (older action names); 20 factual
   > questions; the example prompts of the paper (Fig. 1, 3) and the dataset card.

3. Image with the library versions of the training date (transformers 4.41.2, peft 0.11.1, auto-gptq 0.7.1, torch 2.2.1).
4. First probe: generation in batches stopped with
   `RuntimeError: The temp_state buffer is too small in the exllama backend for GPTQ with act-order`; fixed with
   `exllama_set_max_input_length`. The chat prompt gave no plan at all ("Let's follow Emma from the kitchen
   cabinet to the office.").
5. Before blaming the adapter we checked it: weights non-zero, loaded as stored, and applied (they change the output).
   So the prompt was wrong. We compared the next-token probabilities with and without the adapter for 25 starts: after
   `You are Lucio` it continues with " a house hold robot whos participating in the robocup 24 ... You can only perform tasks using
   the following actions: ...", then `### User request : ...`, `### Assistant : <plan>`. From "You can only" on, two
   different starts give the same text, and the mean token probability over the first 300 tokens is 0.99. Only the
   first sentence is uncertain. The text is `RECOVERED` in `docker/rdmm_common.py`.
6. Prompt choice on the 30 development items, by the rule set beforehand (`docker/probe_format.py`):

| prompt | plans correct / 30 | loss of the reference plan |
| --- | --- | --- |
| Llama 3 chat, instruction only | 0 | 2.839 |
| Llama 3 chat, with the actions of Table II | 0 | 0.595 |
| question/answer, instruction/response, input/output, plain | 0 | 1.90 to 2.31 |
| recovered text, 8 versions of the first sentence | 28 to 29 | 0.079 to 0.109 |

   Six versions had 29; the one with the lowest loss was taken (`recovered_comma_no_bos`). The choice between them hardly matters.
7. Checked the metric: all 19,721 reference plans match themselves; of 3,823 plans with the last call removed or the
   place changed, none was accepted.
8. Runs: the demo twice (seed 2025), and once more with a new draw of items and examples (seed 2026; 28 of its 400 items are also in the first draw).
   GPU at most 67 C, 2 CPUs, one container at a time.
9. Before offering the files to the authors: the demo now separates "all checks" (FAIL) from "plans" (PASS) in its last lines and exit code,
   `docker/plan.py` was added, and `docker/fetch_models.sh` continues interrupted downloads and checks the SHA-256 of
   the two weight files (tested with a local server that cuts the connection). A complete third run with seed 2025 gave the same 1,390 plans
   as run 1, and 9.71 GB again.

## Result

Plan accuracy in %, 40 items per category (seed 2025: runs 1 and 2, same numbers; seed 2026: run 3):

| category | RDMM-8B, seed 2025 | seed 2026 | *paper, own test* | base + 20, seed 2025 | seed 2026 | *paper, own test* | base + 20 own, seed 2025 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Follow | 97.5 | 95.0 | *98.00* | 75.0 | 37.5 | *53.33* | 95.0 |
| Guide | 87.5 | 77.5 | *82.00* | 25.0 | 37.5 | *29.20* | 42.5 |
| Count | 85.0 | 80.0 | *89.00* | 75.0 | 47.5 | *34.33* | 87.5 |
| Meet | 97.5 | 95.0 | *100.00* | 87.5 | 75.0 | *72.00* | 87.5 |
| Greet | 92.5 | 95.0 | *99.50* | 57.5 | 27.5 | *49.50* | 50.0 |
| Describe | 82.5 | 92.5 | *84.00* | 32.5 | 12.5 | *30.00* | 60.0 |
| Talk | 75.0 | 62.5 | *90.40* | 30.0 | 32.5 | *36.20* | 37.5 |
| Find | 97.5 | 97.5 | *92.33* | 40.0 | 45.0 | *47.33* | 80.0 |
| Locomotion | 95.0 | 97.5 | *94.00* | 67.5 | 50.0 | *67.00* | 67.5 |
| Manipulation | 75.0 | 75.0 | *93.60* | 32.5 | 20.0 | *22.80* | 55.0 |
| **mean** | **88.50** | **86.75** | *92.28* | **52.25** | **38.50** | *44.17* | **66.25** |

End of the demo output (run 2, final image):

```
[demo] ok   RDMM 88.5 % >= 82.3
[demo] ok   gain 36.2 points >= 24.0
[demo] FAIL memory 9.71 GB <= 9.35
[demo] RESULT: FAIL
```

"base + 20" is the base model with the actions of Table II and 20 examples, two per category. "Own" uses 20 examples of
the item's own category; the paper does not say which of the two it did. The paper columns were measured on other items with
an unknown rule: **they show the order of magnitude, not agreement**. The category means leave out "Simple" (only 5
such items in the file, all correct with both models); the paper's means over the same 10 categories are 92.28 and 44.17.

Other metrics, mean of the 10 categories:

| metric | RDMM-8B, 2025 / 2026 | base + 20, 2025 / 2026 |
| --- | --- | --- |
| exact string match (also the words in Respond) | 53.8 / 52.5 | 30.2 / 9.5 |
| sequence of functions only | 91.2 / 90.2 | 68.5 / 48.5 |
| functions and arguments, Respond calls dropped | 91.8 / 91.0 | 58.8 / 45.2 |

The base model depends much on the 20 examples and items drawn (52.25 against 38.50); RDMM does not (88.50 against 86.75).

**Which plans fail** (46 of 400 in run 1): 13 differ only in a `Respond` call, 11 only in an argument, 22 in other calls.
Part of this is the reference: the file has two conventions for the same kind of request. The 138
instructions with "biggest object", "smallest object", "tallest object" and so on are answered with `Vision_Ask` in 94 items and with `Search_Object` in 44.
The wording explains it only in part: all 44 have the form "tell me what is the ... object on the ...", but 7 items
with `Vision_Ask` have the same form. This costs RDMM 3 of the 400 items of run 1 and none of run 3. Also, a person is `'tallest'` in some
items and `'tallest person'` in others. Real errors exist too: "At trashcan, meet Fleur and escort to exit" ends in
`Follow()` without `Move_To('exit')`.

**Examples of the paper and the dataset card.** "give me the biggest cup from the dishwasher" gives the plan of the card in the
newer action names. The long request of Fig. 3 (guide, give an apple, introduce yourself) gives a
complete plan in one go. "Who created you, and what is recent competition you've participated in?" does not: the
paper shows an answer with ARAI LAB and robocup 24, our run gives a search for invented persons. The recovered
prompt has no text about the robot's own history, while the paper describes system messages with a personal memory.
From some other starts (`###`, or a doubled start token) the adapter writes one more sentence: "You are created by the ARAI
LAB team from Pusan National University in South Korea." What follows it changes from run to run, so it is partly invented.
We added only this sentence to the prompt (`docker/plan.py --memory`, tried after the main runs, outside the criterion):

| request | recovered prompt | with the sentence |
| --- | --- | --- |
| "Who created you?" | `Respond('William Madas')` | `Respond('The ARAI LAB team from Pusan National University in south korea')` |
| "What is your team's name?" | `Respond('My team's name is AGI')` | `Respond('My team is from Pusan National University in south korea')` |
| Fig. 3, long request, last call | "... I have participated in robocup 24" | "... My team is from Pusan National University in south korea. We participated in robocup 24" |
| Fig. 3, "Who created you, and what is recent competition ..." | wrong plan | still a wrong plan |

The development items stay at 29 of 30. So the personal memory of the paper works through the prompt, but the
authors' text for it is not known.

**Memory at batch size 1.** The demo measures 9.71 GB for the whole process (`nvidia-smi`), of which 8.66 GB at most are
tensors. A separate test after emptying PyTorch's cache gives 7.95 GiB (8.5 GB), and 7.71 GiB with the
adapter in 16 bit. The paper says 8.5 GB of VRAM (and 1.1 GB of RAM) in the text, for the model alone on
Jetson boards, and shows 9.8 (no unit in the figure) for RDMM-8 in Fig. 5, "VRAM consumption" of the complete framework.
It does not say how the two were measured, at which batch size or prompt length, or whether GB means 10^9 or 2^30 bytes. The two figures
lie on both sides of our limit. We compared in units of 10^9 bytes; 9.71 GB are 9.04 GiB, which would be within 10 % of 8.5 GiB.
The criterion and its result stay as they were.

**Speed.** 15 to 19 tokens/s on an RTX 3090 (shared computer, indicative); the paper's 6.12 tokens/s are for a Jetson Orin AGX, not comparable.

**Other checks, not in the criterion.** 20 factual questions: the metric only asks for a single `Respond`, and reading the
answers shows several wrong ones ("who plays spock in the original star trek": Zachary Quinto). `dataset.json`, 10
items per category: the older plans have other arguments and calls, so the score there says nothing about quality.

## How to reproduce

```
git clone -b osrr-docker https://github.com/OpenSourceRoboticsRepos/shadynasrat__RDMM.git
cd shadynasrat__RDMM
docker build -t rdmm:demo .
./docker/fetch_models.sh <data>          # 7.1 GB, resumable, no account
mkdir -p <out> && chmod 777 <out>
docker run --rm --gpus all -v <data>:/data:ro -v <out>:/out rdmm:demo
# choice of the prompt:
docker run --rm --gpus all -v <data>:/data:ro -v <out>:/out rdmm:demo python /opt/rdmm/probe_format.py
# plans for your own instructions (about 10 GB of GPU memory):
docker run --rm --gpus all -v <data>:/data:ro rdmm:demo python /opt/rdmm/plan.py "follow Emma from the couch to the office"
```

The demo prints each check. Its exit code tells only whether the plans are as expected (checks 1 and 2); with
`-e STRICT=1` it is 0 only if all three checks are met (now 1, because of the memory).

About 20 minutes and 23 GB of GPU memory with the batch size of 8 used here. All plans are written to `<out>/results.json`.

## Limitations / notes

- Test items, their categories (keyword rules) and the metric are ours. The items come from a file named
  `train_dataset.json`: at most 1000 examples were used in training, but some of ours may be among them, and the templates surely are.
- Not run: RDMM-7B and RDMM-0.5B (not released), GPT-4o baselines (paid), Mistral and Qwen baselines, Jetson speeds, the robot
  framework (VLM, YOLOv10, Whisper, TTS) and the 1.3k images (not found).
- The base model is a third-party 4-bit copy under the Meta Llama 3 licence; its text is downloaded with it.
- Our runs used 2 CPUs. Nothing was trained.

## Reviewer note (2026-12-24)

All plans were scored again from the saved outputs with a separate parser: the same verdict for every item (RDMM-8B 88.50 and 86.75 %, base model 52.25 and 38.50 %,
with examples of the own category 66.25 %). The outputs of the two complete demo runs are identical for the 400 test items (one of the 140 older items differs). Training size: epoch 0.146177 after 1000 steps
gives 6,841 examples; the adapter's configuration names the astronomer base model. The criterion was written at 10:53 and the model ran for the first time at 11:08
(the copy in our working folder was saved later). The result stays **partial**: test items and metric are ours, and the memory check failed.
