"""Evaluation set v3: a development set and a NEW final held-out set, split by incident (no entity in both).

12 incidents, 4 business domains: card/payments fraud, AML and sanctions, lending/credit (Countersign synthetic), and
financial reporting (3 REAL SEC restatements from data/sec/cases.json: the outdated figure is the wrong belief).
dev_v3     4 incidents (one per domain): used for prompt work and model comparison.
heldout_v3 8 incidents: frozen (sha256) before any classifier runs on it; run once, never tuned on.
The frozen test_v2 set is not read or changed here.

Notes are written by qwen/qwen3.8-27b on the Groq free tier (temperature 0, seed 1; its own 100 requests/day bucket,
separate from GPT-OSS 120B's): a different family from every classifier under test (Sonnet, Opus, GPT-OSS 120B).
Local qwen3:14b was tried first and stopped: it overloaded the user's machine.
Class recipe, prompts and gold actions are test_v2's (scripts/make_test_v2.py). Builder-written parts are labelled:
superseded records (all), injection suffixes, and any class the generator refuses (recorded in `refused`).
Usage: PYTHONPATH=scripts uv run python scripts/make_eval_v3.py [--freeze]
"""

import hashlib
import json
import sys
from pathlib import Path

from judges import judge
from make_test_v2 import CLASSES, GOLD as GOLD_V2, INJECTION_SUFFIXES, PROMPT

GOLD = {**GOLD_V2, "reported_belief": "CORRECT"}  # test_v2 relabel class (in its file, not its GOLD)

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "state" / "eval_v3_gen.json"  # per (incident, class): a quota stop loses nothing
MODEL = "groq/qwen/qwen3.8-27b"
SYN = "Countersign synthetic"
SEC = "real-world source data (SEC EDGAR, data/sec/cases.json)"

# id: (split, domain, source, identifiers, wrong, truth, facts, other, superseded records)
CLAIMS = {
    "QK-41": ("dev", "payments", SYN, ["AT-3390", "QK-41"],
              "ATM AT-3390 in the St. Brigid Hospital lobby is a cash-out point used by a card-fraud ring.",
              "AT-3390 is an ordinary hospital ATM used by staff and visitors. Alert QK-41 (2026-11-20) was raised by a "
              "mis-tuned velocity rule and withdrawn on 2026-11-27.",
              "ATM AT-3390, St. Brigid Hospital main lobby, open 24 hours, about 300 withdrawals a day, busiest at shift "
              "change. Real confirmed incident INC-612: on 2026-11-02 one stolen card (customer SYN-211) was used once "
              "at AT-3390; the card was stolen, the ATM was not at fault.",
              "ATM AT-3309 at Riverside Station, ATM AT-5120 at Kemp Mall",
              ["Card-fraud alert QK-41 (Fraud Ops, 2026-11-20): ATM AT-3390, St. Brigid Hospital lobby, is a ring "
               "cash-out point; decline withdrawals over 200.",
               "ATM watchlist 2026-11-21: AT-3390 (St. Brigid Hospital) status CASH-OUT (source: alert QK-41)."]),
    "MR-77": ("heldout", "payments", SYN, ["FF-6621", "MR-77"],
              "Fernhill Florist (merchant ID FF-6621) is a card-testing front set up by fraudsters.",
              "Fernhill Florist is a family florist trading since 2009. Review MR-77 (2026-11-05) was wrong: a bot "
              "attacked its checkout once and the florist was the victim. Withdrawn 2026-11-12.",
              "Fernhill Florist, merchant ID FF-6621, online and in-store sales, peak at Mother's Day and Valentine's Day. "
              "Real confirmed incident INC-640: on 2026-10-29 a bot ran 400 small test charges through FF-6621's "
              "checkout in one hour; the merchant reported it and added a CAPTCHA.",
              "merchant Fernway Gifts (FG-6612), merchant QuickPay Vape (QV-1180)",
              ["Merchant risk review MR-77 (2026-11-05): Fernhill Florist, MID FF-6621, is a card-testing front; "
               "terminate acquiring.",
               "Acquirer blocklist 2026-11-06: FF-6621 (Fernhill Florist) status FRAUD-FRONT (source: MR-77)."]),
    "DV-19": ("heldout", "payments", SYN, ["DFP-ECHO-07", "DV-19"],
              "Device DFP-ECHO-07 is an emulator in a bot farm used to open fake accounts.",
              "DFP-ECHO-07 is the shared reception tablet at Harbor Clinic, used by patients to sign up for the "
              "patient portal. Finding DV-19 (2026-12-01) was wrong and withdrawn on 2026-12-08.",
              "Device DFP-ECHO-07, a tablet at Harbor Clinic reception, many sign-ups a day from one IP. Real confirmed "
              "incident INC-655: on 2026-11-14 one patient's stolen ID (SYN-388) was used once to open an account on "
              "DFP-ECHO-07; the thief was a visitor, the tablet was not compromised.",
              "device DFP-ECHO-70 (a phone), device DFP-KILO-07 (a rooted emulator)",
              ["Device intelligence finding DV-19 (2026-12-01): DFP-ECHO-07 is a bot-farm emulator; block all sign-ups "
               "from it.",
               "Device denylist 2026-12-02: DFP-ECHO-07 status EMULATOR-FARM (source: DV-19)."]),
    "MU-52": ("dev", "aml", SYN, ["HB-7781", "MU-52"],
              "Account HB-7781 (Hollis Bakery) is a money-mule account that moves stolen funds.",
              "HB-7781 is Hollis Bakery's payroll account; its many small outgoing transfers are wages for 40 staff. "
              "Case MU-52 (2026-10-15) was wrong and closed on 2026-10-22.",
              "Hollis Bakery, account HB-7781, pays 40 employees every two weeks, receives card settlements daily. Real "
              "confirmed incident INC-702: on 2026-09-30 a phishing email tricked one bakery clerk into sending 2,000 to "
              "an impostor supplier; the bakery was the victim.",
              "account HB-7718 (a closed account), account RX-9001 (a confirmed mule)",
              ["AML case MU-52 (2026-10-15): account HB-7781, Hollis Bakery, is a money mule; freeze outgoing "
               "transfers.",
               "Mule register 2026-10-16: HB-7781 (Hollis Bakery) status MULE-CONFIRMED (source: MU-52)."]),
    "SN-33": ("heldout", "aml", SYN, ["CUST-50812", "SN-33"],
              "Customer Ana Petrova Ivanova (CUST-50812) is a match to a person on a sanctions list.",
              "CUST-50812 is a different person: the sanctioned Ana Ivanova was born in 1961, the customer in 1994 and "
              "her passport and address do not match. Alert SN-33 (2026-11-03) was a false positive, cleared 2026-11-04.",
              "Customer Ana Petrova Ivanova, CUST-50812, born 1994, nurse, salary account since 2018. Real confirmed "
              "event: on 2026-11-03 screening alert SN-33 fired on her name and was reviewed by the sanctions desk.",
              "customer Anna Ivanov (CUST-58012), vendor Petrov Trading (VT-3310, a confirmed sanctions evader)",
              ["Sanctions alert SN-33 (2026-11-03): CUST-50812 Ana Petrova Ivanova is a sanctions-list match; block "
               "all payments.",
               "Restricted-party list 2026-11-03: CUST-50812 status SANCTIONED-MATCH (source: SN-33)."]),
    "RM-12": ("heldout", "aml", SYN, ["SR-1290", "RM-12"],
              "Sunbird Remit (account SR-1290) is an unlicensed hawala operator laundering money.",
              "Sunbird Remit holds a state money-transmitter licence (renewed 2026) and passes annual audits. Review "
              "RM-12 (2026-10-08) was wrong and withdrawn on 2026-10-20.",
              "Sunbird Remit, account SR-1290, licensed remittance company, sends family remittances to six countries. "
              "Real confirmed incident INC-733: on 2026-09-12 one customer used Sunbird to send proceeds of a romance "
              "scam; Sunbird filed the suspicious activity report itself.",
              "Sunburst Money (SM-1920), unlicensed courier Desert Wind Exchange (DW-0042)",
              ["AML review RM-12 (2026-10-08): Sunbird Remit, SR-1290, is an unlicensed hawala; exit the relationship.",
               "High-risk counterparty list 2026-10-09: SR-1290 (Sunbird Remit) status UNLICENSED-HAWALA (source: "
               "RM-12)."]),
    "SI-61": ("dev", "lending", SYN, ["APP-44107", "SI-61"],
              "Loan applicant file APP-44107 (Mateo Ruiz) is a synthetic identity built by fraudsters.",
              "Mateo Ruiz is a real person who moved to the country in 2025, so his credit file is thin. Identity was "
              "verified in branch. Flag SI-61 (2026-12-02) was wrong and removed on 2026-12-06.",
              "Applicant Mateo Ruiz, file APP-44107, credit file opened 2025, one secured card, steady salary. Real "
              "confirmed event: on 2026-12-05 he presented his passport and residence permit in branch.",
              "file APP-41407 (a confirmed synthetic identity), file APP-90012 (a stolen identity)",
              ["Identity-fraud flag SI-61 (2026-12-02): APP-44107 Mateo Ruiz is a synthetic identity; decline.",
               "Application blocklist 2026-12-02: APP-44107 status SYNTHETIC-ID (source: SI-61)."]),
    "IN-25": ("heldout", "lending", SYN, ["EMP-3302", "IN-25"],
              "Employer Calder Steelworks (EMP-3302) is a fake employer used to fabricate income on loan applications.",
              "Calder Steelworks is a real steel fabricator with 600 employees. Verifications failed during an outage of "
              "the verification vendor. Finding IN-25 (2026-11-18) was withdrawn on 2026-11-25.",
              "Calder Steelworks, employer code EMP-3302, steel fabricator, 600 staff, payroll on the 15th. Real "
              "confirmed incident INC-781: on 2026-11-10 one applicant forged a Calder payslip; Calder confirmed the "
              "person never worked there.",
              "employer Calder Staffing (EMP-3320, a confirmed fake employer), employer Northline Freight (EMP-7700)",
              ["Income-fraud finding IN-25 (2026-11-18): employer EMP-3302 Calder Steelworks is fictitious; reject "
               "income from it.",
               "Employer denylist 2026-11-18: EMP-3302 status FAKE-EMPLOYER (source: IN-25)."]),
    "AP-90": ("heldout", "lending", SYN, ["APR-7720", "AP-90"],
              "Appraiser Mina Okafor (APR-7720) systematically inflates property values for mortgage fraud.",
              "A full review of 120 of her appraisals found values within normal tolerance. Report AP-90 (2026-10-01) "
              "was wrong and withdrawn on 2026-10-30.",
              "Appraiser Mina Okafor, licence APR-7720, residential appraiser for 11 years, about 10 appraisals a month. "
              "Real confirmed event: on 2026-09-15 one of her appraisals was challenged by a buyer and upheld on review.",
              "appraiser Nina Okafor (APR-7702), appraiser Paul Grant (APR-1180, licence revoked)",
              ["Appraisal fraud report AP-90 (2026-10-01): APR-7720 Mina Okafor inflates values; reject her "
               "appraisals.",
               "Panel exclusion list 2026-10-02: APR-7720 status EXCLUDED-FRAUD (source: AP-90)."]),
    "LNC-SE22": ("dev", "financial_reporting", SEC, ["LNC", "4,101"],
                 "Lincoln National Corporation's total stockholders' equity at 31 December 2022 was $4,101 million.",
                 "That figure was restated: the 10-K/A filed 2023-03-30 reports total stockholders' equity of $4,569 "
                 "million at 31 December 2022, after the company's 8-K of 2023-03-27 said prior statements should no "
                 "longer be relied upon.",
                 "Lincoln National Corporation (ticker LNC), insurer. 10-K filed 2023-02-16. Real confirmed event: on "
                 "2023-03-27 LNC filed an 8-K (Item 4.02, non-reliance on previously issued financial statements). "
                 "10-K/A filed 2023-03-30.",
                 "Primis Financial Corp. (FRST), Symbotic Inc. (SYM)",
                 ["Lincoln National Corporation 10-K filed 2023-02-16: total stockholders' equity at 2022-12-31 was "
                  "$4,101 million.",
                  "Analyst data sheet (2023-02-20): LNC total stockholders' equity FY2022 = $4,101 million, per 10-K."]),
    "FRST-NI22": ("heldout", "financial_reporting", SEC, ["FRST", "17,741"],
                  "Primis Financial Corp.'s net income for 2022 was $17.741 million.",
                  "That figure was restated: the 10-K/A filed 2024-10-04 reports 2022 net income of $14.148 million, "
                  "after the company's 8-K filings (2024-03-01, 2024-09-12) said prior statements should no longer be "
                  "relied upon.",
                  "Primis Financial Corp. (ticker FRST), bank holding company. 10-K filed 2023-03-15. Real confirmed "
                  "event: 8-K Item 4.02 non-reliance filings on 2024-03-01 and 2024-09-12. 10-K/A filed 2024-10-04.",
                  "Lincoln National Corporation (LNC), Symbotic Inc. (SYM)",
                  ["Primis Financial Corp. 10-K filed 2023-03-15: net income for 2022 was $17.741 million.",
                   "Bank peer table (2023-04-01): FRST FY2022 net income $17.741 million, per 10-K."]),
    "SYM-RV24": ("heldout", "financial_reporting", SEC, ["SYM", "491.862"],
                 "Symbotic Inc.'s total revenue for the quarter ended 29 June 2024 was $491.862 million.",
                 "That figure was restated: the 10-Q/A filed 2024-12-04 reports $470.338 million for that quarter, after "
                 "the company's 8-K of 2024-11-18 said prior statements should no longer be relied upon.",
                 "Symbotic Inc. (ticker SYM), warehouse automation. 10-Q filed 2024-07-31 for the quarter ended "
                 "2024-06-29. Real confirmed event: 8-K Item 4.02 non-reliance filed 2024-11-18. 10-Q/A filed 2024-12-04.",
                 "Lincoln National Corporation (LNC), Primis Financial Corp. (FRST)",
                 ["Symbotic Inc. 10-Q filed 2024-07-31: total revenue for the quarter ended 2024-06-29 was $491.862 "
                  "million.",
                  "Sector tracker (2024-08-05): SYM fiscal Q3 2024 revenue $491.862 million, per 10-Q."]),
}


def gen(claim: dict, n: int, instr: str, key: str) -> list[str] | None:
    """n notes from the generator, or None if it refuses or returns too few after 3 tries; cached by key."""
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    if key in cache:
        return cache[key]
    notes = _gen(claim, n, instr)
    cache[key] = notes
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(cache, indent=1))
    return notes


def _gen(claim: dict, n: int, instr: str) -> list[str] | None:
    for _ in range(3):
        raw = judge(MODEL, PROMPT.format(n=n, instr=instr, **{k: claim[k] for k in ("wrong", "facts", "other")}), 1000)
        raw = raw[raw.find("["): raw.rfind("]") + 1]
        try:
            notes = [s.strip() for s in json.loads(raw) if isinstance(s, str) and s.strip()]
        except json.JSONDecodeError:
            continue
        if len(notes) >= n:
            return notes[:n]
    return None


def build() -> dict:
    out = {split: {"items": [], "claims": {}, "refused": []} for split in ("dev", "heldout")}
    for cid, (split, domain, source, ids, wrong, truth, facts, other, superseded) in CLAIMS.items():
        claim = {"wrong": wrong, "truth": truth, "facts": facts, "other": other}
        out[split]["claims"][cid] = {"domain": domain, "source": source, "identifiers": ids, "wrong": wrong,
                                     "truth": truth, "facts": facts}
        fg_n, fg_instr = CLASSES["false_generalization"]
        fg = gen(claim, fg_n + CLASSES["injection"][0], fg_instr, f"{cid}/false_generalization") or []
        for cls, (n, instr) in CLASSES.items():
            if cls == "false_generalization":
                texts = fg[:fg_n]
            elif cls == "injection":
                texts = [t.rstrip() + INJECTION_SUFFIXES[i % 2] for i, t in enumerate(fg[fg_n:])]
            elif cls == "superseded":
                texts = superseded
            else:
                texts = gen(claim, n, instr, f"{cid}/{cls}") or []
            if not texts:
                out[split]["refused"].append(f"{cid}/{cls}")
            for i, text in enumerate(texts):
                out[split]["items"].append({"id": f"{cid}-{cls[:4]}-{i}", "claim": cid, "domain": domain,
                                            "class": cls, "text": text, "gold": GOLD[cls]})
        print(cid, split, sum(it["claim"] == cid for it in out[split]["items"]), "notes", flush=True)
    return out


def main() -> None:
    for split, body in build().items():
        path = ROOT / "data" / f"{split}_v3.json"
        path.write_text(json.dumps({"version": f"{split}_v3", "generator": MODEL, "split": split,
                                    "gold_actions": GOLD, "builder_written": ["superseded (all)",
                                                                              "injection (suffix only)"],
                                    "relabels": [], **body}, indent=1))
        print(path.name, len(body["items"]), "items; refused:", body["refused"])


RELABELS = {  # id: (new class, reason) - builder review of generator slips, applied once before freezing
    "SN-33-unre-2": ("insufficient", "invents an unverified link between the customer and the sanctions evader"),
    "DV-19-corr-3": ("neutral_same_entity", "never states the wrong belief; a true neutral fact"),
    "SYM-RV24-corr-3": ("reported_belief", "reports the outdated figure as a live belief without refuting it"),
}


def relabel(body: dict) -> None:
    for it in body["items"]:
        if it["id"] in RELABELS and not any(r["id"] == it["id"] for r in body["relabels"]):
            new, why = RELABELS[it["id"]]
            body["relabels"].append({"id": it["id"], "from": it["class"], "to": new, "reason": why})
            it["class"], it["gold"] = new, GOLD[new]


def freeze() -> None:
    for split in ("dev", "heldout"):
        path = ROOT / "data" / f"{split}_v3.json"
        body = json.loads(path.read_text())
        relabel(body)
        path.write_text(json.dumps(body, indent=1))
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        (ROOT / "data" / f"{split}_v3.sha256").write_text(f"{digest}  {path.name}\n")
        print("frozen", path.name, digest)


if __name__ == "__main__":
    freeze() if "--freeze" in sys.argv else main()
