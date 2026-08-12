import csv
import json
import os
import re
import sqlite3

DATA ="data"

def _load_employees():
    with open(os.path.join(DATA,"employees.csv"), newline="") as f:
        return {r["employee_id"]: r for r in csv.DictReader(f)}

def _load_policy():
    with open(os.path.join(DATA,"travel_policy.md"), encoding="utf-8") as f:
        raw = f.read()
    out ={}
    for block in re.split(r"\n##\s+", raw)[1:]:
        header, _, body = block.partition("\n")
        sec_id = header.split(":")[0].strip()
        title =header.split(":")[1].strip() if ":" in header else header
        out[sec_id] = {"section_id": sec_id, "title": title, "text": body.strip()}
    return out


EMPLOYEES = _load_employees()
POLICY_SECTIONS = _load_policy()

with open(os.path.join(DATA,"approval_matrix.json"), encoding="utf-8") as f:
    MATRIX = json.load(f)

RANK = MATRIX["approver_rank"]

def get_employee(employee_id):
    return EMPLOYEES.get((employee_id or "").strip().upper())

def get_expense_history(employee_id,limit=5):
    db= os.path.join(DATA,"expenses.db")
    if not os.path.exists(db):
        return {"recent": [], "ytd_approved_total": 0.0}

    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    cur.execute("SELECT category,amount,status, submitted_date FROM expenses "
                "WHERE employee_id=? ORDER BY submitted_date DESC LIMIT ?", 
            (employee_id, limit))

    recent = [dict(r) for r in cur.fetchall()]
    cur.execute("SELECT COALESCE(SUM(amount),0) " \
    "FROM expenses WHERE employee_id=? AND status='approved'", (employee_id,),)

    total = cur.fetchone()[0]
    con.close()
    return {"recent": recent, "ytd_approved_total": round(total,2)}


def retrieve_policy(query, top_k=5):
    q=set(re.findall(r"[a-z]{3,}", (query or "").lower()))
    scored =sorted (
        POLICY_SECTIONS.values(),
        key=lambda s: len(q & set(re.findall(r"[a-z]{3,}", (s["title"] + s["text"]).lower()))),
        reverse=True
    )
    picked ={s["section_id"]: s for s in scored[:top_k]}
    for always in ("TP-2","TP-10"):
        picked[always] = POLICY_SECTIONS[always]
    return list(picked.values())

def lookup_approval_matrix(amount, category, employee):
    amount = float(amount or 0)
    rationale = []
    if amount > MATRIX["hard_reject_limit"]:
        return {"required_approver": "vp_finance", "exceeds_hard_limit": True,
                 "auto_approve_allowed": False, 
                 "rationale": [f"Amount {amount} exceeds hard reject limit {MATRIX['hard_reject_limit']}(TP-4)"]}

    level ="none"
    for tier in MATRIX["tiers"]:
        if tier["min"] <= amount <= tier["max"]:
            level = tier["required_approver"]
            rationale.append(f"Amount {amount} falls within {tier['min']}-{tier['max']} range (TP-3)")
            break

    rank = lambda l: RANK.index(l) if l in RANK else -1

    override = MATRIX["category_overrides"].get(category)
    if override and rank(override["min_approver"]) > rank(level):
        rationale.append(override["reason"])
        level = override["min_approver"]

    if "contractor" in (employee.get("role", "").lower() if employee else "") and rank(level) < rank("manager"):
        rationale.append(MATRIX["contractor_rules"]["note"])
        level = "manager"

    return {"required_approver": level, "exceeds_hard_limit": False,
            "auto_approve_allowed": level == "none", "rationale": rationale}

def missing_required_fields(request_type, details):
    details = details or {}
    return[f for f in MATRIX["required_fields"].get(request_type, [])
           if not str(details.get(f, "")).strip()]