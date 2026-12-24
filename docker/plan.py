"""Print the plan that RDMM-8B writes for each instruction given on the command line."""
import argparse

import rdmm_common as rc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instruction", nargs="+")
    parser.add_argument("--memory", default="", help="facts about the robot, added to the prompt")
    args = parser.parse_args()
    model, tokenizer = rc.load_model()
    for text in args.instruction:
        prompt = rc.FORMATS[rc.DEFAULT_FORMAT](text)
        if args.memory:
            prompt = rc.add_memory(prompt, args.memory)
        plan = rc.clean(rc.generate(model, tokenizer, [prompt], batch=1)[0])
        print(f"{text}\n    -> {plan}", flush=True)


if __name__ == "__main__":
    main()
