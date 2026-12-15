"""Build the router dataset: seeds + template expansion + hard cases, split by group; plus the challenge set.

Run from the repository root:  python finetuning/router/build_dataset.py
Outputs data/{train,val,test,challenge}.jsonl (deterministic, seed 13).
All questions were written by the project's AI assistant (seeds, templates, challenge set); no LLM
paraphrasing step was used and no human reviewed every label (see README 13.3 caveats).
"""

from __future__ import annotations

import itertools
import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import challenge2_questions as challenge2  # noqa: E402
import challenge_questions as challenge  # noqa: E402
import seed_questions as seeds  # noqa: E402

SEED = 13
STATUS = ["delivered", "canceled", "shipped", "unavailable", "approved", "invoiced", "processing"]
YEAR = ["2016", "2017", "2018"]
CAT = ["bed and bath", "health and beauty", "sports and leisure", "computer accessories", "furniture",
       "toys", "watches and gifts", "auto", "perfumery", "garden tools", "housewares", "electronics"]
STATE = ["Sao Paulo", "Rio de Janeiro", "Minas Gerais", "Bahia", "Parana", "Rio Grande do Sul", "Santa Catarina"]
PAY = ["credit card", "boleto", "voucher", "debit card"]
MONTH = ["January", "March", "May", "July", "September", "November", "December"]
N = ["3", "5", "10", "20"]
ITEM = ["phone", "pair of shoes", "laptop", "dress", "blender", "book", "watch", "toy", "jacket"]
STAGE = ["approved", "invoiced", "processing", "shipped", "delivered"]
DAYS = ["5", "10", "15", "20", "30"]
ISSUE = ["a damaged product", "a late delivery", "a rude seller", "a missing item", "a wrong item"]

# (template_id, [forms]) ; forms share slots
SQL_TEMPLATES = [
    ("sql_count_status_year", ["How many {STATUS} orders were there in {YEAR}?", "number of {STATUS} orders in {YEAR}", "Count the orders with status {STATUS} placed in {YEAR}."]),
    ("sql_count_status_state", ["How many {STATUS} orders came from customers in {STATE}?", "{STATE}: number of {STATUS} orders", "Show the count of {STATUS} orders for {STATE}."]),
    ("sql_top_categories", ["What are the top {N} product categories by number of orders?", "top {N} categories by order count", "List the {N} best selling categories."]),
    ("sql_revenue_category", ["What is the total revenue of the {CAT} category?", "total sales for {CAT}", "How much money did {CAT} products bring in?"]),
    ("sql_review_category", ["What is the average review score for {CAT} products?", "avg rating of {CAT}", "How are {CAT} products rated on average?"]),
    ("sql_price_category", ["What is the average price of products in {CAT}?", "average item price, {CAT} category", "How expensive are {CAT} items on average?"]),
    ("sql_payment_count", ["How many orders were paid with {PAY}?", "number of {PAY} payments", "Count payments made by {PAY}."]),
    ("sql_top_sellers", ["List the top {N} sellers by revenue.", "who are the {N} biggest sellers?", "Which {N} sellers earned the most?"]),
    ("sql_orders_month", ["How many orders were placed in {MONTH} {YEAR}?", "orders in {MONTH} {YEAR}", "What was the order volume in {MONTH} of {YEAR}?"]),
    ("sql_delivery_days_state", ["What is the average delivery time in days for orders in {STATE}?", "avg days to deliver in {STATE}", "How long does delivery to {STATE} take on average?"]),
    ("sql_late_year", ["How many orders were delivered later than estimated in {YEAR}?", "late deliveries count {YEAR}", "In {YEAR}, how many deliveries missed the estimated date?"]),
    ("sql_customers_state", ["How many customers are located in {STATE}?", "customer count for {STATE}", "How many buyers live in {STATE}?"]),
    ("sql_freight_category", ["What is the average freight value for {CAT} orders?", "avg shipping cost {CAT}", "How much do customers pay for freight on {CAT}?"]),
    ("sql_payment_total_year", ["What is the total payment value in {YEAR}?", "total paid in {YEAR}", "How much did customers pay overall during {YEAR}?"]),
    ("sql_reviews_stars", ["How many reviews gave {N} stars?", "number of {N}-star reviews", "Count reviews with a score of {N}."]),
    ("sql_products_category", ["How many products are listed in the {CAT} category?", "product count for {CAT}", "How many different {CAT} products exist?"]),
    ("sql_max_price_category", ["What is the most expensive product in {CAT}?", "priciest {CAT} item", "Which {CAT} product has the highest price?"]),
    ("sql_sellers_state", ["How many sellers are based in {STATE}?", "sellers in {STATE}", "Number of merchants located in {STATE}."]),
    ("sql_order_value_year", ["What is the average order value in {YEAR}?", "avg basket value {YEAR}", "How much does a typical order cost in {YEAR}?"]),
    ("sql_installments_avg", ["What is the average number of installments for {PAY} payments?", "avg installments, {PAY}", "How many installments do {PAY} customers usually choose?"]),
    ("sql_orders_items", ["How many items were sold in the {CAT} category in {YEAR}?", "{CAT} items sold {YEAR}", "Units sold for {CAT} during {YEAR}."]),
    ("sql_share_status", ["What percentage of orders in {YEAR} were {STATUS}?", "share of {STATUS} orders {YEAR}", "How big is the proportion of {STATUS} orders in {YEAR}?"]),
]

POLICY_TEMPLATES = [
    ("pol_return_window", ["How many days do I have to return a {ITEM}?", "return window for a {ITEM}?", "Can I send back a {ITEM} after {DAYS} days?"]),
    ("pol_refund_time", ["How long does it take to get my refund on a {PAY} payment?", "refund time for {PAY}", "When will I get my money back if I paid by {PAY}?"]),
    ("pol_cancel_stage", ["Can I cancel an order that is already {STAGE}?", "is cancellation possible when the status is {STAGE}", "Am I able to cancel once my order is {STAGE}?"]),
    ("pol_defective", ["What happens if my {ITEM} arrives defective?", "my {ITEM} is broken, what are my options", "Who covers a faulty {ITEM}?"]),
    ("pol_wrong_item", ["What should I do if I received the wrong {ITEM}?", "wrong {ITEM} delivered, how do I fix it", "The seller sent a different {ITEM}; what is the process?"]),
    ("pol_late_delivery", ["What can I do if my order has not arrived after {DAYS} days?", "package still not here after {DAYS} days", "My delivery is {DAYS} days late; what are the rules?"]),
    ("pol_freight_refund", ["Do I get the shipping fee back when I return a {ITEM}?", "is freight refunded for a returned {ITEM}", "Who pays shipping when sending a {ITEM} back?"]),
    ("pol_boleto", ["How long is a boleto valid for?", "when does my boleto expire", "What happens if I pay the boleto after {DAYS} days?"]),
    ("pol_installments", ["Can I pay in {N} installments with a {PAY}?", "installment rules for {PAY}", "Is paying in {N} installments allowed?"]),
    ("pol_complaint", ["How do I file a complaint about {ISSUE}?", "complain about {ISSUE} - where", "What is the process to report {ISSUE}?"]),
    ("pol_support", ["How can I contact customer support?", "support phone or email?", "What are the customer service hours?"]),
    ("pol_escalation", ["What if support does not solve my problem about {ISSUE}?", "how are unresolved complaints about {ISSUE} escalated", "Who handles my case if the seller ignores {ISSUE}?"]),
    ("pol_refuse_package", ["Can I refuse the package at delivery if it is {ISSUE}?", "decline a delivery with {ISSUE}", "Am I allowed to reject a parcel with {ISSUE}?"]),
    ("pol_partial_cancel", ["Can I cancel only one item of an order that is {STAGE}?", "cancel part of my order when {STAGE}", "Is partial cancellation possible for {STAGE} orders?"]),
    ("pol_voucher", ["Are {PAY} payments refundable?", "refund policy for {PAY}", "If I return a {ITEM}, how is a {PAY} payment refunded?"]),
    ("pol_seller_cancel", ["What happens if the seller cancels my {ITEM} order?", "seller cancelled my order, do I get refunded", "Can a seller cancel an order I already paid for by {PAY}?"]),
    ("pol_used_return", ["Can I return a used {ITEM}?", "returns of opened {ITEM}", "Is a used {ITEM} eligible for return?"]),
    ("pol_cancel_fee", ["Is there a fee to cancel an order when it is {STAGE}?", "does canceling at {STAGE} cost money", "What does cancelling a {STAGE} order cost me?"]),
    ("pol_remove_order", ["How do I remove my order if it is {STAGE}?", "Can I delete my {ITEM} order when it is {STAGE}?", "delete order status {STAGE}, allowed?"]),
    ("pol_damage_proof", ["What proof do I need to claim a damaged {ITEM}?", "evidence required for a broken {ITEM} claim", "Do I need photos to return a damaged {ITEM}?"]),
]

CONNECT = [" and ", ", and also ", ". Also, ", "; additionally, ", " and, separately, "]
SQL_FOR_BOTH = ["sql_count_status_year", "sql_late_year", "sql_payment_count", "sql_customers_state", "sql_top_sellers",
                "sql_delivery_days_state", "sql_share_status", "sql_reviews_stars", "sql_installments_avg", "sql_orders_items"]


def fill(form: str, rng: random.Random) -> str:
    def pick(match: re.Match[str]) -> str:
        return rng.choice(globals()[match.group(1)])

    return re.sub(r"\{([A-Z]+)\}", pick, form)


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", text.lower()).strip()


def expand(templates, label, per_template, rng, source="template"):
    rows = []
    for template_id, forms in templates:
        for _ in range(per_template):
            rows.append({"question": fill(rng.choice(forms), rng), "label": label,
                         "source": source, "template_id": template_id})
    return rows


def lowercase_noise(text: str, rng: random.Random) -> str:
    """Hard-case noise: drop punctuation/case or swap two adjacent letters in a long word."""
    if rng.random() < 0.5:
        return normalize(text) if rng.random() < 0.5 else text.lower().rstrip("?.")
    words = text.split()
    candidates = [i for i, w in enumerate(words) if len(w) > 5 and w.isalpha()]
    if candidates:
        i = rng.choice(candidates)
        w = words[i]
        j = rng.randrange(1, len(w) - 2)
        words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]
    return " ".join(words)


def build_rows() -> list[dict]:
    rng = random.Random(SEED)
    rows: list[dict] = []
    for label, items in (("sql", seeds.SQL), ("policy", seeds.POLICY), ("both", seeds.BOTH)):
        rows += [{"question": q, "label": label, "source": "manual", "template_id": None} for q in items]
    rows += expand(SQL_TEMPLATES, "sql", 30, rng)
    rows += expand(POLICY_TEMPLATES, "policy", 30, rng)
    sql_lookup = dict(SQL_TEMPLATES)
    pol_ids = [t for t, _ in POLICY_TEMPLATES]
    for sql_id in SQL_FOR_BOTH:
        for _ in range(40):
            pol_id = rng.choice(pol_ids)
            a = fill(rng.choice(sql_lookup[sql_id]), rng).rstrip("?.")
            b = fill(rng.choice(dict(POLICY_TEMPLATES)[pol_id]), rng)
            first, second = (a, b) if rng.random() < 0.6 else (b.rstrip("?."), a + "?")
            text = first + rng.choice(CONNECT) + second[0].lower() + second[1:]
            rows.append({"question": text if text.endswith("?") else text + "?", "label": "both",
                         "source": "template", "template_id": f"both_{sql_id}"})
    # hard cases (~15%): noisy copies of random template rows (same label, new wording)
    templated = [r for r in rows if r["source"] == "template"]
    for r in rng.sample(templated, int(0.15 * len(rows))):
        rows.append({**r, "question": lowercase_noise(r["question"], rng), "source": "noisy"})
    # dedupe (normalized exact), drop anything equal to a challenge or baseline question
    banned = {normalize(q) for group in (challenge.SQL, challenge.POLICY, challenge.BOTH) for q in group}
    seen, unique = set(), []
    for r in rows:
        key = normalize(r["question"])
        if key in seen or key in banned:
            continue
        seen.add(key)
        unique.append(r)
    for i, r in enumerate(unique, 1):
        r["id"] = f"r-{i:04d}"
        r["group"] = r["template_id"] or r["id"]
    return unique



# --- Phase 15: the same failure class the end-to-end evaluation exposed (policy rules that ask for a number
# versus data questions with the same words). Added to train/val only; test/challenge sets are untouched.
UNIT = ["days", "business days", "hours"]
CONTACT = ["e-mail", "chat", "return", "refund"]
POLICY_NUMERIC = [
    ("pol_num_return_defect", ["How many days after delivery can I ask for a replacement of a defective {ITEM}?", "number of days I have to report a faulty {ITEM}", "How long, in days, can I return a broken {ITEM}?"]),
    ("pol_num_refund_wait", ["How many business days until the money is back after the seller accepts my returned {ITEM}?", "how many days does a refund to my {PAY} take", "What is the maximum number of days to receive a {PAY} refund?"]),
    ("pol_num_installment_cap", ["Up to how many installments is a {PAY} order split into?", "what is the limit on the number of installments", "How many installments can I choose at most?"]),
    ("pol_num_support_reply", ["How many {UNIT} does support need to reply to a {CONTACT} request?", "support response time for a {CONTACT} request in {UNIT}?", "How quickly, in {UNIT}, will support answer my {CONTACT} message?"]),
    ("pol_num_cancel_confirm", ["How many hours until a cancellation of a {STAGE} order is confirmed?", "how long to confirm cancelling when {STAGE}", "How many hours does support take to confirm a cancel request?"]),
    ("pol_num_attempts", ["How many delivery attempts happen before a package returns to the seller?", "number of times the carrier retries a failed delivery", "How many tries does the courier get?"]),
    ("pol_num_delivery_window", ["How many days is the usual estimated delivery window?", "in how many days should my order normally arrive", "What is the typical number of days between purchase and the estimated date?"]),
    ("pol_num_ship_deadline", ["How many business days does the seller have to hand the {ITEM} to the carrier?", "seller shipping deadline in days", "How many days after approval must the package be shipped?"]),
    ("pol_num_voucher", ["How long, in months, does a voucher last?", "how many months until my voucher expires", "What is the validity period of a voucher in months?"]),
    ("pol_num_methods", ["How many payment methods does the marketplace accept?", "number of accepted ways to pay", "Which and how many payment options exist at checkout?"]),
    ("pol_num_escalation", ["How many business days does a supervisor take to give a final answer?", "escalated case answer time in business days", "How long, in business days, is an escalation reviewed?"]),
    ("pol_num_boleto_pay", ["How many days do I have to pay a boleto before the order is canceled?", "boleto payment deadline in days", "How many days does a boleto stay payable?"]),
]
SQL_LOOKALIKE = [
    ("sql_num_installments_count", ["How many {PAY} payments used {N} installments?", "number of payments with more than {N} installments", "Count the payments split in {N} installments."]),
    ("sql_num_slow_delivery", ["How many orders took more than {DAYS} days to be delivered?", "number of orders delivered after {DAYS} days", "Count deliveries slower than {DAYS} days."]),
    ("sql_num_approval_days", ["What is the average number of days between purchase and approval in {YEAR}?", "avg days from purchase to approval {YEAR}", "How many days does approval take on average in {YEAR}?"]),
    ("sql_num_status_state", ["How many {STATUS} orders are there per state?", "number of {STATUS} orders in each state", "Break down {STATUS} orders by state."]),
    ("sql_num_reviews_year", ["How many {N}-star reviews were written in {YEAR}?", "number of reviews with {N} stars in {YEAR}", "Count the {YEAR} reviews scoring {N}."]),
    ("sql_num_photos", ["How many products have more than {N} photos?", "number of products with at least {N} photos", "Count products with {N} or more photos."]),
    ("sql_num_max_items", ["What is the largest number of items in a single order?", "maximum items per order", "How many items does the biggest order contain?"]),
    ("sql_num_seller_products", ["How many sellers sell more than {N} different products?", "number of sellers with over {N} products", "Count sellers offering at least {N} products."]),
    ("sql_num_payment_methods", ["How many different payment types appear in {YEAR}?", "number of distinct payment methods used in {YEAR}", "Which payment types were used in {YEAR} and how many are there?"]),
]


def build_extra_rows(taken: set[str]) -> tuple[list[dict], list[dict]]:
    """Return (train_rows, val_rows) for the Phase 15 templates; every group goes wholly to one split."""
    rng = random.Random(SEED + 1)
    rows = expand(POLICY_NUMERIC, "policy", 30, rng) + expand(SQL_LOOKALIKE, "sql", 30, rng)
    pol_lookup = dict(POLICY_NUMERIC)
    sql_lookup = dict(SQL_LOOKALIKE)
    for sql_id in SQL_FOR_BOTH[:6]:
        for _ in range(25):
            pol_id = rng.choice([t for t, _ in POLICY_NUMERIC])
            a = fill(rng.choice(dict(SQL_TEMPLATES)[sql_id]), rng).rstrip("?.")
            b = fill(rng.choice(pol_lookup[pol_id]), rng)
            rows.append({"question": a + rng.choice(CONNECT) + b[0].lower() + b[1:], "label": "both",
                         "source": "template", "template_id": f"both2_{sql_id}"})
    banned = {normalize(q) for g in (challenge.SQL, challenge.POLICY, challenge.BOTH, challenge2.SQL, challenge2.POLICY, challenge2.BOTH) for q in g}
    train, val, seen = [], [], set(taken)
    groups = sorted({r["template_id"] for r in rows})
    val_groups = set(groups[::5])
    for r in rows:
        key = normalize(r["question"])
        if key in seen or key in banned:
            continue
        seen.add(key)
        r["group"] = r["template_id"]
        (val if r["template_id"] in val_groups else train).append(r)
    return train, val


def split_by_group(rows: list[dict]) -> dict[str, list[dict]]:
    """Stratified 70/15/15 split where all rows of a group (template) land in the same split."""
    rng = random.Random(SEED)
    out: dict[str, list[dict]] = {"train": [], "val": [], "test": []}
    for label in ("sql", "policy", "both"):
        groups: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            if r["label"] == label:
                groups[r["group"]].append(r)
        names = sorted(groups)
        rng.shuffle(names)
        total = sum(len(groups[g]) for g in names)
        filled = {"train": 0, "val": 0, "test": 0}
        targets = {"train": 0.70 * total, "val": 0.15 * total, "test": 0.15 * total}
        for g in names:  # fill the split furthest below its target
            part = max(filled, key=lambda s: targets[s] - filled[s])
            out[part] += groups[g]
            filled[part] += len(groups[g])
    for part in out:
        rng.shuffle(out[part])
    return out


def write(name: str, rows: list[dict]) -> None:
    path = HERE / "data" / f"{name}.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")


def main() -> None:
    (HERE / "data").mkdir(exist_ok=True)
    base = build_rows()
    splits = split_by_group(base)
    extra_train, extra_val = build_extra_rows({normalize(r["question"]) for r in base})
    next_id = len(base) + 1
    for part, extra_rows in (("train", extra_train), ("val", extra_val)):
        for r in extra_rows:
            r["id"] = f"r-{next_id:04d}"
            next_id += 1
        splits[part] += extra_rows
        random.Random(SEED).shuffle(splits[part])
    for name, rows in splits.items():
        write(name, rows)
    chal = [{"id": f"c-{i:03d}", "question": q, "label": label, "source": "challenge", "template_id": None, "group": f"c-{i:03d}"}
            for i, (q, label) in enumerate(
                [(q, "sql") for q in challenge.SQL] + [(q, "policy") for q in challenge.POLICY] + [(q, "both") for q in challenge.BOTH], 1)]
    write("challenge", chal)
    chal2 = [{"id": f"d-{i:03d}", "question": q, "label": label, "source": "challenge2", "template_id": None, "group": f"d-{i:03d}"}
             for i, (q, label) in enumerate(
                 [(q, "sql") for q in challenge2.SQL] + [(q, "policy") for q in challenge2.POLICY] + [(q, "both") for q in challenge2.BOTH], 1)]
    write("challenge2", chal2)
    for name, rows in {**splits, "challenge": chal, "challenge2": chal2}.items():
        counts = {l: sum(r["label"] == l for r in rows) for l in ("sql", "policy", "both")}
        print(f"{name:10s} {len(rows):5d}  {counts}")
    train_q = {normalize(r["question"]) for r in splits["train"]}
    leaks = sum(normalize(r["question"]) in train_q for name in ("val", "test") for r in splits[name])
    groups = {n: {r["group"] for r in rows} for n, rows in splits.items()}
    assert not (groups["train"] & groups["test"]) and not (groups["train"] & groups["val"]), "group leakage"
    print("exact-duplicate leaks train->val/test:", leaks)


if __name__ == "__main__":
    main()
