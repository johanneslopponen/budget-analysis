import logging
import os
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)

# Use Google's official genai client as in the user's example:
# from google import genai
# client = genai.Client()
# response = client.models.generate_content(model='gemini-2.5-flash', contents='...')

try:
    from google import genai
except Exception:  # ImportError or other
    genai = None

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

BATCH_PROMPT_PREFIX = (
    "You are a transaction labeler. Given multiple transaction descriptions and amounts,"
    " choose the best label for each transaction from the list of existing labels provided below."
    "\n\nI will provide the labels as a numbered list. You MUST respond with one numbered line per transaction in the same order as the input."
    " Each output line must start with the transaction number, followed by a closing parenthesis or colon, then EITHER the exact label text"
    " (as shown in the list) or the label number. You may optionally append a confidence score between 0 and 1 separated by a space."
    " Do not include any other text, commentary, or punctuation.\n\n"
    "Labels below (use the exact text or the number):\n"
)

# Per-transaction template used when building the batch prompt
BATCH_ITEM_TEMPLATE = "Transaction {idx}: {text} - {amount}\n"


class GeminiError(Exception):
    pass


def _get_client():
    if genai is None:
        raise GeminiError(
            "The 'google.genai' library is not installed. Install it with: `pip install google-genai` "
            "(see https://ai.google.dev/gemini-api/docs/quickstart for details)."
        )
    # The client reads the API key from the environment variable `GEMINI_API_KEY`.
    return genai.Client()


def _call_gemini_client(client, prompt: str) -> str:
    # Call the genai client to generate content using the specified model.
    response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)

    # The response object usually exposes a `.text` property; fall back to other structures.
    text = getattr(response, "text", None)
    if not text:
        try:
            data = response
            if hasattr(data, "candidates") and data.candidates:
                cand = data.candidates[0]
                text = (
                    getattr(cand, "content", None)
                    or getattr(cand, "text", None)
                    or str(cand)
                )
            elif hasattr(data, "output"):
                out = data.output
                if isinstance(out, (list, tuple)) and out:
                    first = out[0]
                    text = (
                        getattr(first, "content", None)
                        or getattr(first, "text", None)
                        or str(first)
                    )
                else:
                    text = str(out)
            elif hasattr(data, "responses") and data.responses:
                first = data.responses[0]
                text = (
                    getattr(first, "content", None)
                    or getattr(first, "text", None)
                    or str(first)
                )
        except Exception:
            text = None

    if not text:
        raise GeminiError(f"Unable to extract text from response: {response!r}")

    return str(text).strip()


def parse_label_from_response(resp_text: str) -> Tuple[str, Optional[float]]:
    parts = resp_text.strip().split()
    if not parts:
        return "other", None
    label = parts[0].strip().lower().strip(",.")
    score = None
    if len(parts) > 1:
        try:
            score = float(parts[1])
        except Exception:
            score = None
    return label, score


from tracker.models import Label


def _build_batch_prompt(items: List[Tuple[int, str, float]]) -> Tuple[str, List[str]]:
    # gather existing labels from DB
    label_qs = list(Label.objects.all())
    label_names = [lbl.name for lbl in label_qs]
    # ensure labels aren't empty
    label_names = [ln for ln in label_names if ln]
    # do not sort: preserve DB order (or id) to keep mapping stable for users
    # build numbered label list
    labels_list_text = ""
    for i, ln in enumerate(label_names, start=1):
        labels_list_text += f"{i}) {ln}\n"

    prompt = BATCH_PROMPT_PREFIX + labels_list_text + "\n"
    for i, (_id, text, amount) in enumerate(items, start=1):
        prompt += BATCH_ITEM_TEMPLATE.format(idx=i, text=text, amount=amount)
    prompt += "\n"
    return prompt, label_names


def _parse_batch_response(
    response_text: str, n: int, label_names: List[str]
) -> List[Tuple[str, Optional[float]]]:
    # Expecting numbered lines like: "1) groceries 0.95" or "2: rent"
    lines = [ln.strip() for ln in response_text.splitlines() if ln.strip()]
    results: List[Tuple[str, Optional[float]]] = []

    # prepare mapping for label numbers -> exact names and a lowercase set for text matching
    number_to_label = {str(i + 1): name for i, name in enumerate(label_names)}
    lower_to_label = {name.lower(): name for name in label_names}

    import re

    for i in range(1, n + 1):
        if len(lines) >= i:
            raw = lines[i - 1]
            # extract after numbering if present
            m = re.match(r"^\s*(\d+)\s*[)\.:\-]?\s*(.*)$", raw)
            if m:
                leading_num = m.group(1)
                remainder = m.group(2)
            else:
                leading_num = None
                remainder = raw

            # parse label and optional score from remainder
            label_token, score = parse_label_from_response(remainder)

            chosen_label = None
            # if model returned the number, map to label
            if label_token and label_token.isdigit() and label_token in number_to_label:
                chosen_label = number_to_label[label_token]
            # else, if model returned a text label, map case-insensitively
            elif label_token and label_token.lower() in lower_to_label:
                chosen_label = lower_to_label[label_token.lower()]
            # else, if leading number present, use that
            elif leading_num and leading_num in number_to_label:
                chosen_label = number_to_label[leading_num]

            if not chosen_label:
                chosen_label = "other"
                score = None

            results.append((chosen_label, score))
        else:
            results.append(("other", None))
    return results


def label_transactions(
    items: List[Tuple[int, str, float]],
) -> List[Tuple[int, str, Optional[float]]]:
    """Label multiple transactions by batching up to N items into one request.

    The management command will control the batch size (e.g., 100). This function
    sends a single prompt containing all transactions and parses the multi-line
    response into labels in the same order.
    """
    client = _get_client()
    results: List[Tuple[int, str, Optional[float]]] = []
    if not items:
        return results

    prompt, label_names = _build_batch_prompt(items)
    try:
        response_text = _call_gemini_client(client, prompt)
        parsed = _parse_batch_response(response_text, len(items), label_names)
    except GeminiError:
        logging.exception("Batch labeling failed")
        # Fallback: mark all as 'other'
        parsed = [("other", None) for _ in items]

    for (tx_id, _text, _amount), (label, score) in zip(items, parsed):
        results.append((tx_id, label, score))
    return results


DESCRIPTION_BATCH_PROMPT_PREFIX = (
    "You are a transaction describer. Given multiple transaction descriptions and amounts,"
    " generate a short description (maximum 6 words) for each transaction."
    " Stay close to existing labels if possible, but choose a better description if none fit well."
    " Avoid using 'other' as a description; prefer a meaningful short phrase."
    "\n\nI will provide the labels as a numbered list for reference. You MUST respond with one numbered line per transaction in the same order as the input."
    " Each output line must start with the transaction number, followed by a closing parenthesis or colon, then the description."
    " Do not include any other text, commentary, or punctuation.\n\n"
    "Labels for reference (you can use similar terms):\n"
)

DESCRIPTION_BATCH_ITEM_TEMPLATE = "Transaction {idx}: {text} - {amount}\n"


def _build_description_batch_prompt(items: List[Tuple[int, str, float]]) -> str:
    # gather existing labels from DB for reference
    label_qs = list(Label.objects.all())
    label_names = [lbl.name for lbl in label_qs]
    label_names = [ln for ln in label_names if ln]
    labels_list_text = ""
    for i, ln in enumerate(label_names, start=1):
        labels_list_text += f"{i}) {ln}\n"

    prompt = DESCRIPTION_BATCH_PROMPT_PREFIX + labels_list_text + "\n"
    for i, (_id, text, amount) in enumerate(items, start=1):
        prompt += DESCRIPTION_BATCH_ITEM_TEMPLATE.format(
            idx=i, text=text, amount=amount
        )
    prompt += "\n"
    return prompt


def _parse_description_batch_response(response_text: str, n: int) -> List[str]:
    lines = [ln.strip() for ln in response_text.splitlines() if ln.strip()]
    results: List[str] = []

    import re

    for i in range(1, n + 1):
        if len(lines) >= i:
            raw = lines[i - 1]
            # extract after numbering
            m = re.match(r"^\s*(\d+)\s*[)\.:\-]?\s*(.*)$", raw)
            if m:
                description = m.group(2).strip()
            else:
                description = raw.strip()
            # limit to max 6 words
            words = description.split()
            if len(words) > 6:
                description = " ".join(words[:6])
            results.append(description)
        else:
            results.append("")
    return results


def generate_ai_descriptions(
    items: List[Tuple[int, str, float]],
) -> List[Tuple[int, str]]:
    """Generate AI descriptions for multiple transactions by batching into one request.

    Returns list of (tx_id, description) tuples.
    """
    client = _get_client()
    results: List[Tuple[int, str]] = []
    if not items:
        return results

    prompt = _build_description_batch_prompt(items)
    try:
        response_text = _call_gemini_client(client, prompt)
        parsed = _parse_description_batch_response(response_text, len(items))
    except GeminiError:
        logging.exception("Batch description generation failed")
        # Fallback: empty descriptions
        parsed = [""] * len(items)

    for (tx_id, _text, _amount), description in zip(items, parsed):
        results.append((tx_id, description))
    return results
