import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import random

np.random.seed(42)
random.seed(42)

TYPES = ["TRANSFER", "CASH_OUT", "PAYMENT", "CASH_IN", "DEBIT"]
FRAUD_TYPES = ["TRANSFER", "CASH_OUT"]

def _make_account(prefix="C"):
    return f"{prefix}{random.randint(1_000_000_000, 9_999_999_999)}"

def generate_transactions(n=400):
    rows = []
    base = datetime(2024, 1, 1)
    accounts = [_make_account("C") for _ in range(60)]
    merchants = [_make_account("M") for _ in range(10)]

    for i in range(n):
        t = random.choice(TYPES)
        step = random.randint(1, 744)
        amount = round(np.random.lognormal(9, 1.5), 2)
        orig = random.choice(accounts)
        dest = random.choice(merchants) if t == "PAYMENT" else random.choice(accounts)
        old_o = round(random.uniform(0, 500_000), 2)
        new_o = max(0, round(old_o - amount, 2)) if t in ["CASH_OUT", "TRANSFER"] else round(old_o + amount, 2)
        old_d = round(random.uniform(0, 300_000), 2)
        new_d = round(old_d + amount, 2)

        # PaySim pattern: frauds are TRANSFER / CASH_OUT that empty the sender account
        is_fraud = 0
        if t in FRAUD_TYPES and random.random() < 0.10:
            is_fraud = 1
            amount = round(np.random.lognormal(12, 0.5), 2)
            old_o = amount
            new_o = 0.0
            new_d = round(old_d + amount, 2)

        if is_fraud:
            ml_score = round(random.uniform(0.78, 0.99), 3)
        else:
            u = random.random()
            if u < 0.04:
                ml_score = round(random.uniform(0.80, 0.90), 3)
            elif u < 0.16:
                ml_score = round(random.uniform(0.50, 0.79), 3)
            else:
                ml_score = round(random.uniform(0.0, 0.48), 3)

        if ml_score >= 0.80:
            risk = "ELEVE"
        elif ml_score >= 0.50:
            risk = "MODERE"
        else:
            risk = "FAIBLE"

        rows.append({
            "id": f"TX-{10000+i}",
            "step": step,
            "timestamp": base + timedelta(hours=step),
            "type": t,
            "amount": amount,
            "nameOrig": orig,
            "nameDest": dest,
            "oldbalanceOrg": old_o,
            "newbalanceOrig": new_o,
            "oldbalanceDest": old_d,
            "newbalanceDest": new_d,
            "isFraud": is_fraud,
            "ml_score": ml_score,
            "risk_level": risk,
        })

    rows += _laundering_patterns(accounts, base, start_idx=len(rows))
    return pd.DataFrame(rows).sort_values("step").reset_index(drop=True)


def _laundering_patterns(accounts, base, start_idx):
    """Classic laundering shapes (cycles, fan-out to mules, fan-in) so the graph has structure to detect."""
    rows = []
    pool = accounts[:]
    random.shuffle(pool)

    def tx(orig, dest, step, amount, t="TRANSFER", fraud=1, score=None):
        if score is None:
            score = round(random.uniform(0.82, 0.99), 3)
        risk = "ELEVE" if score >= 0.80 else "MODERE" if score >= 0.50 else "FAIBLE"
        old_d = round(random.uniform(0, 300_000), 2)
        rows.append({
            "id": f"TX-{10000 + start_idx + len(rows)}",
            "step": step,
            "timestamp": base + timedelta(hours=step),
            "type": t,
            "amount": round(amount, 2),
            "nameOrig": orig,
            "nameDest": dest,
            "oldbalanceOrg": round(amount, 2),
            "newbalanceOrig": 0.0,
            "oldbalanceDest": old_d,
            "newbalanceDest": round(old_d + amount, 2),
            "isFraud": fraud,
            "ml_score": score,
            "risk_level": risk,
        })

    # Cycle of 4: money goes around and comes back, minus small "fees"
    ring = pool[0:4]
    amt = 182_000
    for i in range(4):
        tx(ring[i], ring[(i + 1) % 4], 210 + 3 * i, amt)
        amt *= 0.97

    # Cycle of 3
    ring = pool[4:7]
    amt = 96_000
    for i in range(3):
        tx(ring[i], ring[(i + 1) % 3], 430 + 4 * i, amt)
        amt *= 0.98

    # Fan-out to 6 mules, then each mule cashes out to the same collector (smurfing)
    source, mules, collector = pool[7], pool[8:14], pool[14]
    for j, m in enumerate(mules):
        part = random.uniform(38_000, 46_000)
        tx(source, m, 260 + j, part)
        tx(m, collector, 268 + j, part * 0.99, t="CASH_OUT")

    # Fan-in: many small senders to one account, moderate scores (not confirmed fraud)
    senders, sink = pool[15:21], pool[21]
    for j, s in enumerate(senders):
        tx(s, sink, 520 + 2 * j, random.uniform(8_000, 15_000), fraud=0,
           score=round(random.uniform(0.55, 0.76), 3))

    return rows


def generate_alerts(df):
    suspicious = df[df["risk_level"].isin(["ELEVE", "MODERE"])].copy()
    statuses = ["EN_ATTENTE", "EN_COURS", "CONFIRME", "FAUX_POSITIF"]
    weights =  [0.45,         0.25,       0.20,       0.10]
    rows = []
    for i, (_, tx) in enumerate(suspicious.iterrows()):
        rows.append({
            "alert_id": f"ALT-{1000+i}",
            "tx_id": tx["id"],
            "risk_level": tx["risk_level"],
            "amount": tx["amount"],
            "nameOrig": tx["nameOrig"],
            "nameDest": tx["nameDest"],
            "ml_score": tx["ml_score"],
            "type": tx["type"],
            "step": tx["step"],
            "timestamp": tx["timestamp"],
            "status": random.choices(statuses, weights)[0],
            "analyst": random.choice(["A.Benali", "S.Ould", "F.Mansouri", None]),
            "comment": "",
        })
    return pd.DataFrame(rows)


_TX = None
_AL = None

def get_transactions():
    global _TX
    if _TX is None:
        _TX = generate_transactions(400)
    return _TX.copy()

def get_alerts():
    global _AL
    if _AL is None:
        _AL = generate_alerts(get_transactions())
    return _AL.copy()


RISK_COLOR = {"ELEVE": "#ef4444", "MODERE": "#f59e0b", "FAIBLE": "#22c55e"}
RISK_BG    = {"ELEVE": "#fef2f2", "MODERE": "#fffbeb", "FAIBLE": "#f0fdf4"}
STATUS_COLOR = {
    "EN_ATTENTE":  "#6b7280",
    "EN_COURS":    "#3b82f6",
    "CONFIRME":    "#ef4444",
    "FAUX_POSITIF":"#22c55e",
}
