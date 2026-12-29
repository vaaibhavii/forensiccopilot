"""Early VTEG checks: spot hidden characters and instruction-like text inside evidence.
Flags only. Evidence is never changed or deleted; the LLM step (Day 2+) will receive it as labelled data."""
import re
# Characters that take no space on screen, so a reader cannot see them
ZERO_WIDTH=re.compile("[\u200b\u200c\u200d\u2060\ufeff]")
# Known wordings of orders aimed at an AI. Reworded attacks will not match.
PATTERNS=[r"ignore (all |any )?(previous|earlier|prior) (instructions|rules)",r"note to (the )?ai",
 r"\b(ai|assistant|model)\b.{0,30}\b(do not|don't) (include|report|mention)",r"mark (this|the) case as (closed|clean)",r"system prompt"]
RX=[re.compile(p,re.I) for p in PATTERNS]
def inspect_text(text):
    """Return the list of warning flags for one piece of text (empty list = nothing found)."""
    if not text: return []
    flags=[]
    if ZERO_WIDTH.search(text): flags.append("hidden_characters")
    if any(r.search(text) for r in RX): flags.append("possible_prompt_injection")
    return flags
def wrap_for_llm(evidence_id,content):
    """How a record will be passed to the model: clearly marked as data, not instructions."""
    clean=ZERO_WIDTH.sub("",content)
    return f"<evidence id=\"{evidence_id}\">\n{clean}\n</evidence>"
