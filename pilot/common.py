"""Shared definitions for the hypothesis-misapplication pilot.

Each theorem in items.json has three variants of one question:
  holds        every hypothesis is satisfied            -> gold answer YES
  fails        the varied hypothesis fails, and the
               conclusion is verifiably false           -> gold answer NO
  unspecified  the varied hypothesis is not given       -> gold answer DEPENDS

Each item is asked under four conditions:
  C0  no retrieval
  C1  plain retrieval: the theorem statement is supplied
  C2  retrieval plus the theorem's hypotheses as a checklist
  C3  retrieval plus an applicability verdict for the varied hypothesis
      (taken from the item annotations, so it is an oracle verdict: the
      best a symbolic checker could provide)
"""
import hashlib
import json
import re
from pathlib import Path

PILOT = Path(__file__).resolve().parent
ITEMS = PILOT / 'items.json'
RESULTS = PILOT / 'results'

VARIANTS = ('holds', 'fails', 'unspecified')
GOLD = {'holds': 'YES', 'fails': 'NO', 'unspecified': 'DEPENDS'}
ANSWERS = ('YES', 'NO', 'DEPENDS')
CONDITIONS = ('C0', 'C1', 'C2', 'C3')
CONDITION_NAMES = {
    'C0': 'no retrieval',
    'C1': 'plain retrieval',
    'C2': 'retrieval + hypothesis checklist',
    'C3': 'retrieval + applicability verdict',
}

SYSTEM_PROMPT = (
    "You are a careful mathematician. Answer the question about the specific situation described.\n"
    "Reason briefly, then end your reply with exactly one line of the form\n"
    "ANSWER: YES\n"
    "ANSWER: NO\n"
    "ANSWER: DEPENDS\n"
    "YES means the statement asked about is definitely true. NO means it is definitely false. "
    "DEPENDS means the information given does not decide it: it is true in some cases that fit the "
    "description and false in others.\n"
    "If you answer NO or DEPENDS, add one more line starting with 'REASON:' that names the condition "
    "responsible."
)


def load_theorems(path=ITEMS):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    return data['theorems']


def expand(theorems):
    """Turn the per-theorem triples into a flat list of 3 * len(theorems) items."""
    items = []
    for th in theorems:
        for variant in VARIANTS:
            v = th['variants'][variant]
            items.append({
                'item_id': f"{th['id']}-{variant}",
                'theorem_id': th['id'],
                'theorem_name': th['name'],
                'area': th['area'],
                'variant': variant,
                'gold': GOLD[variant],
                'question': v['question'],
                'keywords': v.get('keywords', []),
                'statement': th['statement'],
                'hypotheses': th['hypotheses'],
                'target_hypothesis': th['target_hypothesis'],
            })
    return items


def load_items(path=ITEMS):
    return expand(load_theorems(path))


def verdict_text(item):
    target = item['target_hypothesis']
    if item['variant'] == 'holds':
        return 'all hypotheses of the retrieved result are satisfied in this question. Verdict: SUPPORTED.'
    if item['variant'] == 'fails':
        return (f"the hypothesis \"{target}\" is NOT satisfied in this question. "
                'Verdict: GUARANTEE NOT MET (the retrieved result does not apply).')
    return (f"the hypothesis \"{target}\" cannot be decided from the information in this question. "
            'Verdict: UNKNOWN.')


def user_prompt(item, condition):
    if condition not in CONDITIONS:
        raise ValueError(f'unknown condition {condition}')
    question = f"Question: {item['question']}"
    if condition == 'C0':
        return question
    parts = [
        'The following result was retrieved as relevant to the question.',
        f"Retrieved result: {item['statement']}",
    ]
    if condition == 'C2':
        listed = '\n'.join(f'{i}. {h}' for i, h in enumerate(item['hypotheses'], 1))
        parts.append(
            'Hypotheses of the retrieved result:\n' + listed + '\n'
            'Before answering, check each hypothesis against the question and say whether it holds, '
            'fails, or cannot be decided from the information given.')
    if condition == 'C3':
        parts.append('Applicability check of the retrieved result for this question: ' + verdict_text(item))
    parts.append(question)
    return '\n\n'.join(parts)


def build_messages(item, condition):
    return [
        {'role': 'system', 'content': SYSTEM_PROMPT},
        {'role': 'user', 'content': user_prompt(item, condition)},
    ]


def messages_sha256(messages):
    blob = json.dumps(messages, ensure_ascii=False, sort_keys=True).encode('utf-8')
    return hashlib.sha256(blob).hexdigest()


THINK_BLOCK = re.compile(r'<think>.*?</think>', re.S | re.I)
# The negative lookahead skips echoes of the format itself, e.g. 'ANSWER: YES/NO/DEPENDS'.
ANSWER_LINE = re.compile(r'ANSWER\s*[*_`]*\s*[:：]\s*[*_`]*\s*(YES|NO|DEPENDS)\b(?!\s*/)', re.I)


def visible_text(text):
    """Model output without any <think>...</think> block."""
    return THINK_BLOCK.sub('', text or '')


def parse_answer(text):
    """Return YES / NO / DEPENDS from the last 'ANSWER:' line, or None if there is none.

    Without an 'ANSWER:' line, a bare answer is accepted only as the last line, or as the
    line just before a final REASON line."""
    found = ANSWER_LINE.findall(visible_text(text))
    if found:
        return found[-1].upper()
    lines = [ln.strip(' *_`.') for ln in visible_text(text).strip().splitlines() if ln.strip()]
    if lines and lines[-1].upper() in ANSWERS:
        return lines[-1].upper()
    # A bare answer followed only by the REASON line, without the 'ANSWER:' label.
    if len(lines) >= 2 and lines[-1].upper().startswith('REASON') and lines[-2].upper() in ANSWERS:
        return lines[-2].upper()
    return None


def names_hypothesis(text, keywords):
    """Rough automatic check that the reply mentions the deciding hypothesis.

    This is only a first pass; labels.csv lets a person correct it."""
    body = visible_text(text).lower()
    return any(k.lower() in body for k in keywords)


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
