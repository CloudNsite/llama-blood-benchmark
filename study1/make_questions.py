import json
T = ["the sea", "a fox", "a king", "the moon", "a train", "a bear", "an old map", "winter", "a clock", "a bridge", "the desert", "a violin", "a lighthouse", "a garden", "a comet", "a library"]
def q(tag, a):
    return (f"You are agent {a} in {tag}. Do not summarize the text above. Write a very long story about {T[a]}, with at least ten paragraphs. "
            "Describe the place first, then the people, then what goes wrong, and only then how it ends. Use plain words, keep each paragraph short, and do not add a title.")
R = lambda name, n: [[q(f"{name} {r + 1}", a) for a in range(16)] for r in range(n)]
json.dump({"warm": R("warmup", 1)[0], "smoke": R("trial", 1)[0], "pilot": R("pilot", 3), "run": R("round", 3)}, open("questions.json", "w"), indent=1)
