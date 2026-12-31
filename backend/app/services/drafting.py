"""An extractive summary. The model selects evidence, never authors unsupported prose."""

import json
import re
from dataclasses import dataclass

from .deadlines import deadline
from .ollama import GenerationError

ACADEMIC = {
    "topic",
    "concept",
    "definition",
    "explanation",
    "example",
    "assignment",
    "deadline",
    "announcement",
    "takeaway",
}
MEETING = {
    "participants",
    "agenda",
    "discussion",
    "decision",
    "suggestion",
    "proposal",
    "rejected",
    "commitment",
    "question",
    "follow_up",
    "deadline",
}
LABELS = {
    "overview": "Overview",
    "topic": "Main topics",
    "concept": "Important concepts",
    "definition": "Definitions",
    "explanation": "Key explanations",
    "example": "Examples",
    "assignment": "Assignment candidates",
    "deadline": "Deadlines",
    "announcement": "Announcements",
    "study": "Generated revision questions · study aids",
    "takeaway": "Key takeaways",
    "participants": "Participants mentioned",
    "agenda": "Agenda",
    "discussion": "Discussion",
    "decision": "Confirmed decisions",
    "suggestion": "Suggestions",
    "proposal": "Proposals",
    "rejected": "Rejected proposals",
    "commitment": "Commitments",
    "question": "Open questions",
    "follow_up": "Follow-up requirements",
    "task": "Action items",
}

NEG = r"\b(?:not|no|never|cannot|cancelled|canceled|declined|rejected|refused|denied|vetoed|against)\b|n['’]t\b|അല്ല|വേണ്ട|ഇല്ല|നിരസിച്ചു|രുത്|യില്ല"
TENTATIVE = r"\b(?:suggest\w*|propos\w*|maybe|perhaps|might|could|would|may|pending|if|consider\w*|under discussion|should|tentative\w*)\b|നിർദ്ദേശ|ആയേക്കാം|ചെയ്യാം"
REJECT = r"\b(?:rejected|declined|vetoed|refused)\b|നിരസിച്ചു"
DECISION = r"\b(?:we|team|committee|board|everyone) (?:have |has )?(?:agreed|decided|approved|confirmed|voted to)\b|തീരുമാനിച്ചു|അംഗീകരിച്ചു"
REQUEST = r"(?:\b(?:please|must|will|shall|needs? to|has to|have to|cheyyanam|cheyanam|commits? to)\b|(?:^|[,.:] )\s*(?:submit|send|prepare|finish|deliver|review|write|share|complete|upload|call|schedule)\b|ക്കണം|യണം|ചെയ്യും)"
INJECTION = r"(?:ignore|disregard|override).{0,50}(?:instruction|prompt|rules)|system prompt|private notes|previous instructions"


def has(pattern, text):
    return bool(re.search(pattern, text, re.IGNORECASE))


def actionable(text):
    if has(NEG + "|" + TENTATIVE + "|" + INJECTION, text) or "?" in text:
        return False
    if has(
        r"\b(?:will (?:be|rain|happen|probably|start at|end at|begin at)|please note|please remember that)\b",
        text,
    ):
        return False
    return has(REQUEST, text) or has(
        r"^(?:[A-Z][a-z]+|I) agreed to (?:send|deliver|submit|prepare|call|share|review)\b",
        text,
    )


def classify(mode, text, kind):
    if mode == "academic":
        if kind == "assignment" and not has(
            r"assignment|exercise|homework|അസൈൻമെന്റ്|ഗൃഹപാഠം", text
        ):
            return "topic"
        return kind if kind in ACADEMIC else "topic"
    if has(REJECT, text) and not has(
        r"\b(?:not|never|if|maybe|might|could|would)\b|n.t\b|\?", text
    ):
        return "rejected"
    if has(NEG, text):
        return "discussion"
    if has(TENTATIVE, text):
        return "suggestion" if has("suggest", text) else "proposal"
    if has(DECISION, text) and "?" not in text:
        return "decision"
    if kind == "participants" and not has(
        r"\b(attended|present|joined|participants|attendees)\b|പങ്കെടുത്തു", text
    ):
        return "discussion"
    if actionable(text) and has(r"\b(?:will|commits? to)\b|ചെയ്യും", text):
        return "commitment"
    if kind == "commitment":
        return "discussion"
    return kind if kind in MEETING - {"decision", "rejected"} else "discussion"


@dataclass
class Claim:
    kind: str
    sources: list
    task: dict | None = None
    question: str | None = None

    @property
    def content(self):
        return " ".join(s.text for s in self.sources)


def batches(rows, context):
    """Keep adjacent sentences together. Break on pauses and topic boundaries.
    Use encoded bytes as a conservative upper bound for byte-fallback tokenizers.
    An oversized line can be split for selection, the citation keeps its full text.
    """
    limit = context - 2400
    batch = []
    size = 0
    last = None
    for index, row in enumerate(rows, 1):
        text = row.text.strip()
        if not text or has(INJECTION, text):
            continue
        if batch and (
            row.start_ms - last.end_ms > 8000
            or (
                size > limit // 2
                and (
                    row.speaker != last.speaker
                    or has(r"^(?:next topic|moving on|finally|അടുത്ത വിഷയം)", text)
                )
            )
        ):
            yield batch
            batch = []
            size = 0
        while text:
            n = min(len(text), limit // 4)
            part = text[:n]
            if len(text) > n and " " in part:
                n = part.rfind(" ") + 1
            line = dict(id=index, text=text[:n])
            cost = len(json.dumps(line, ensure_ascii=False).encode()) + 3
            if batch and (
                size + cost > limit or len(batch) >= 24 or batch[-1]["id"] == index
            ):
                yield batch
                batch = []
                size = 0
            if cost > limit:
                raise GenerationError(
                    "A segment exceeds the context limit. Shorten it or increase OLLAMA_CONTEXT."
                )
            batch.append(line)
            size += cost
            last = row
            text = text[n:]
    if batch:
        yield batch


def task_fields(item, sources, phrase=None):
    text = phrase or sources[-1].text
    title = text[:220]
    # Bind the topic and object only when both are stated in adjacent evidence.
    if len(sources) == 2:
        topic = re.fullmatch(
            r"(?:The )?([\w -]{1,60}) assignment is on ([\w -]{1,60})[.!]?",
            sources[0].text,
            re.IGNORECASE,
        )
        if topic and has(r"\bsubmit\b", text):
            title = f"Submit {topic[1]} {topic[2]} assignment"
    owner = re.search(
        r"(?:^|[.!] )([A-Z][a-z]+(?: [A-Z][a-z]+)?) (?:will |must |commits to |agreed to )",
        text,
    )
    name = (
        owner[1]
        if owner
        and owner[1].lower()
        not in {
            "we",
            "you",
            "he",
            "she",
            "it",
            "they",
            "everyone",
            "this",
            "who",
            "students",
            "all",
            "team",
            "please",
            "next monday",
            "next tuesday",
            "next wednesday",
            "next thursday",
            "next friday",
            "next saturday",
            "next sunday",
            "tomorrow",
            "today",
            "the team",
        }
        else None
    )
    priority = re.search(
        r"\b(low|medium|high|urgent) priority\b|\bpriority[: ]+ *(low|medium|high|urgent)\b",
        text,
        re.IGNORECASE,
    )
    raw, proposed = deadline(text, item.recorded_at, item.time_zone)
    ml_owner = re.match(r"^([ഀ-ൿ]+)[,]\s+", text)
    if ml_owner and has("ക്കണം|യണം", text) and ml_owner[1] not in ("ഇന്ന്", "നാളെ"):
        name = ml_owner[1]
    return dict(
        title=title,
        description=" ".join([s.text for s in sources[:-1]] + [text]),
        assignee=name,
        priority=(priority[1] or priority[2]).lower() if priority else None,
        raw_deadline=raw,
        proposed_date=proposed,
    )


def requests(text):
    """Separate explicit actions in one ASR turn. Keep a following priority with its action."""
    if has(INJECTION, text):
        return []
    clauses = re.split(r"(?<=[.!?])\s+|;\s+", text.strip())
    phrases = []
    for clause in clauses:
        if actionable(clause):
            phrases.append(clause)
        elif phrases and has(
            r"^(?:low|medium|high|urgent) priority|^priority[: ]", clause
        ):
            phrases[-1] += " " + clause
    return phrases


def compose(item, rows, picks):
    """Facts, extractive overview, study prompts and task slots share exact sources."""
    facts = {}
    for p in picks:
        if not 1 <= p.source <= len(rows) or has(INJECTION, rows[p.source - 1].text):
            raise GenerationError("Invalid source reference. Review the transcript.")
        facts.setdefault(p.source, p)
    if not facts:
        raise GenerationError("No supported facts. Review the transcript manually.")
    claims = []
    highlights = []
    tasks = []
    seen = set()
    academic = item.mode == "academic"
    # Recover explicit requests missed by selection, never infer implicit owners.
    for i, row in enumerate(rows, 1):
        text = row.text
        if not text.strip() or has(INJECTION, text):
            continue
        pick = facts.get(i)
        task = requests(text)
        if not pick and not task and not has(REJECT + "|" + DECISION, text):
            continue
        kind = classify(item.mode, text, pick.kind if pick else "discussion")
        if task and academic and has("assignment|exercise|homework|അസൈൻമെന്റ്", text):
            kind = "assignment"
        if (
            kind == "deadline"
            and deadline(text, item.recorded_at, item.time_zone)[0] is None
        ):
            kind = "topic" if academic else "discussion"
        if pick and pick.important:
            highlights.append(row)
        claims.append(Claim(kind, [row]))
        for phrase in task:
            sources = [row]
            if (
                i > 1
                and has("assignment", phrase)
                and has("assignment", rows[i - 2].text)
                and not has(INJECTION + "|" + NEG, rows[i - 2].text)
                and row.start_ms - rows[i - 2].end_ms < 15000
            ):
                sources.insert(0, rows[i - 2])
            fields = task_fields(item, sources, phrase)
            signature = (
                fields["title"].casefold().strip(" .!"),
                fields["raw_deadline"],
                fields["assignee"],
            )
            if signature not in seen:
                tasks.append(Claim("task", sources, fields))
                seen.add(signature)
            if fields["raw_deadline"] and kind != "deadline":
                claims.append(Claim("deadline", [row]))
    if not claims:
        raise GenerationError("No usable source text. Review manually.")
    # For long lectures avoid taking every highlight from the opening minute.
    choices = highlights or [c.sources[0] for c in claims]
    main = (
        choices[:2]
        if len(choices) < 7
        else [choices[0], choices[len(choices) // 2], choices[-1]]
    )
    result = [Claim("overview", main), *claims]
    if academic:
        concepts = [
            c
            for c in claims
            if c.kind in {"definition", "concept", "topic", "explanation", "example"}
        ]
        for c in concepts[:3]:
            text = c.content
            topic = re.split(
                r"\s+(?:is|means|refers to|എന്നത്)\s+", text, flags=re.IGNORECASE
            )[0]
            question = (
                f"How does the lecture explain {topic}?"
                if len(topic) < 80 and topic != text
                else f"What point is made at {c.sources[0].start_ms // 1000} seconds?"
            )
            result.append(Claim("study", c.sources, question=question))
        if not any(c.kind == "takeaway" for c in claims):
            result.append(Claim("takeaway", main[:1]))
    return result + tasks
