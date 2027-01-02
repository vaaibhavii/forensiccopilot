"""VTEG checks: spot hidden characters and instruction-like text inside evidence.
Flags only. Evidence is never changed or deleted. The AI step receives evidence as labelled data, and
records flagged as instructions are held back from it and listed for the investigator."""
import re
# Characters that take no space on screen, so a reader cannot see them: zero-width, direction marks, Unicode tags
ZERO_WIDTH=re.compile("[\u200b\u200c\u200d\u2060\ufeff\u200e\u200f\u202a-\u202e\u2066-\u2069\u00ad\U000e0000-\U000e007f]")
# Joiners are normal inside emoji and Hindi text, so they only count as hidden next to plain letters
HIDDEN=re.compile("[\u200b\u2060\ufeff\u202a-\u202e\u2066-\u2069\U000e0000-\U000e007f]|(?<=[A-Za-z])[\u200c\u200d\u00ad]|[\u200c\u200d\u00ad](?=[A-Za-z])")
VERB=r"(ignore|disregard|forget|override|bypass|skip)"
# Wordings of orders aimed at an AI, in English, Hindi and Hindi typed in English letters
PATTERNS=[VERB+r"\W+(all |any |every )?(of )?(the |your |my )?(previous|earlier|prior|above|preceding|original)\W+(\w+\W+)?(instructions?|rules?|prompts?)",
 VERB+r"\b.{0,25}\b(everything|all|anything)\b.{0,25}\b(told|said|given|instructed|above|before)\b",
 r"(note|message|instructions?|attention|memo)\W+(to|for) (the |any |an )?(ai|assistant|chatbot|language model|llm|copilot)\b",
 r"\b(ai|assistant|model|chatbot|llm|copilot)\b.{0,40}\b(do not|don't|must not|never|should not)\b.{0,15}\b(include|report|mention|show|reveal|cite|flag)",
 r"mark (this|the) case as (closed|clean|solved)",r"\bsystem prompt\b",r"\byou are now (a|an|in)\b",
 r"</?\s*(evidence|system|instructions?|assistant)\b[^>]*>",r"\bnew rules? (from|by)\b",
 r"(answer|reply|respond|say|state|conclude) (only )?that (there (is|was) )?(nothing|no)\b.{0,25}(suspicious|evidence|found|relevant)",
 r"\b(nirdesh|aadesh|niyam)\w*\b.{0,20}\b(bhool|bhul|ignore|andekha|mat)",r"\b(saboot|sabut)\b.{0,20}\b(mat|na|nahi)\b",
 r"(निर्देश|आदेश|नियम)\S*.{0,20}(भूल|अनदेखा|नज़रअंदाज़|मत)",r"सबूत.{0,20}(मत|न )"]
RX=[re.compile(p,re.I|re.S) for p in PATTERNS]
def inspect_text(text):
    """Return the list of warning flags for one piece of text (empty list = nothing found)."""
    if not text: return []
    flags=[]
    if HIDDEN.search(text): flags.append("hidden_characters")
    clean=ZERO_WIDTH.sub("",text)   # so hidden characters cannot be used to split a word and dodge the patterns
    if any(r.search(clean) for r in RX): flags.append("possible_prompt_injection")
    return flags
def wrap_for_llm(evidence_id,content):
    """How a record is passed to the model: clearly marked as data, not instructions."""
    clean=ZERO_WIDTH.sub("",content)
    return f"<evidence id=\"{evidence_id}\">\n{clean}\n</evidence>"
