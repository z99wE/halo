# --- Pqcly RLVR verifier reward source (Halo extension, competition submission) ---
# Appended to halo/rewards/graders/verifiable.py by projects/pqcly/grpo/run_trainer.sh.
# A new reward source 'pqc_verifier': the completion (a unified diff) is graded
# mechanically by Pqcly's verifier — patch applies (0.5), PQC present (0.3),
# CBOM complete (0.1), no secret-dependent branches (0.1). No LLM judge anywhere
# in the reward: this is RLVR in the strict sense.
import os as _os
import sys as _sys


@dataclass(frozen=True, kw_only=True)
class PQCVerifierTerm(RewardTerm):
    """The completion is a PQC migration diff, graded by the mechanical verifier."""

    source: ClassVar[str] = "pqc_verifier"

    name: str = "pqc_verifier"


def _pqc_task_from_prompt(prompt):
    """Extract {filename: code} from the row's prompt (message list or rendered string)."""
    import re as _re

    if isinstance(prompt, list):
        text = next((m.get("content", "") for m in prompt if isinstance(m, dict) and m.get("role") == "user"), "")
    else:
        text = str(prompt)
    m = _re.search(r"File: (\S+)\n\n(.*)", text, _re.DOTALL)
    if not m:
        return None
    return {m.group(1): m.group(2)}


def _pqc_verifier_grader(term):
    def grader(prompts, completions, **kwargs):
        _sys.path.insert(0, _os.environ.get("PQCLY_EVAL_DIR", "/workspace/code/eval"))
        from kat_verify import deep_grade as _deep
        from verify_patch import grade as _grade

        scores = []
        for prompt, completion in zip(prompts, completions, strict=True):
            files = _pqc_task_from_prompt(prompt)
            diff = completion_text(completion)
            if not files or not diff or not diff.lstrip().startswith("---"):
                scores.append(0.0)
                continue
            task = {"files": files}
            g = _grade(task, diff)
            d = _deep(files, diff)
            score = 0.0
            if g.get("pass"):
                score += 0.5
            if d.get("has_pqc"):
                score += 0.3
            if d.get("cbom_complete"):
                score += 0.1
            if d.get("no_secret_dependent_branch"):
                score += 0.1
            scores.append(min(score, 1.0))
        return scores

    return grader


RLVR_GRADERS[PQCVerifierTerm] = _pqc_verifier_grader
RLVR_REWARD_SOURCES[PQCVerifierTerm.source] = PQCVerifierTerm
