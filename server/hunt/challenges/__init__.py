from .example_trivia import Trivia
from .memory_matrix import MemoryMatrix
from .dist_threshold import DistThreshold
from .timebank_trivia import TimebankTrivia


# registry of challenges
CHALLENGES = {
    "trivia": Trivia,
    "memory_matrix": MemoryMatrix,
    "dist_threshold": DistThreshold,
    "timebank_trivia": TimebankTrivia,
}

# example json
# {"type": "trivia", "question": "1+1?", "answer": "2"}
#
def build(challenge_config, node=None, store=None, calibration=None):
    cfg = dict(challenge_config)
    # remove "type" from the config
    challenge_type = cfg.pop("type")

    # dist_threshold reads proximity.describe() through a per-node
    # calibration model -- every other challenge type's constructor is
    # unchanged, so only pass it there
    if challenge_type == "dist_threshold":
        return CHALLENGES[challenge_type](cfg, node, store, calibration)

    # return the proper constructor for challenge type
    return CHALLENGES[challenge_type](cfg, node, store)
