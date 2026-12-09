"""Risk analysis. Every output is an estimate from historical reports, never proof of danger or safety."""
import csv, os, re
from collections import Counter
from datetime import datetime, timezone
import numpy as np
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LinearRegression, LogisticRegression

SEED = os.path.join(os.path.dirname(__file__), "..", "..", "ml", "datasets", "starter_phrases.csv")
MIN_CONF = 0.28
DISCLAIMER = "This is an automated estimate from limited historical data. It is not proof of danger or of safety."
INSUFFICIENT = "Insufficient data for reliable analysis."
STEPS = {
 "Harassment": ["Write down what happened: date, place, witnesses.", "Keep messages, screenshots and photos as evidence.", "Consider reporting to the police or your workplace/college complaints committee."],
 "Stalking": ["Keep a log of every time you notice the person.", "Tell a trusted person and share your live location while travelling.", "Report to the police; do not confront the person alone."],
 "Unsafe public place": ["Report the problem (lighting, patrols, CCTV) to the local authority.", "Prefer well-lit, busy routes and travel with someone when possible.", "Share your route with a trusted contact."],
 "Transportation-related": ["Note the vehicle number, route, time and driver details.", "Share the trip with a trusted contact before riding.", "Report to the transport operator and the police."],
 "Physical threat": ["Move to a safe, public place if you can.", "Contact the police or someone you trust now.", "Seek medical care if you were hurt and keep records."],
 "Suspicious activity": ["Do not approach the person; note what you saw and when.", "Tell building security or a neighbour.", "Report repeated activity to the police."],
 "Other safety concern": ["Describe what happened in more detail to get a better suggestion.", "Talk to a trusted person about how you feel.", "Look at the safety guide in the Learn tab."]}
COMMON = "If you are in immediate danger, call your local emergency number now."
HIGH = ("knife", "weapon", "gun", "kill", "attack", "rape", "assault", "beat", "hit me", "kidnap", "forced", "bleed", "drag")
MED = ("follow", "stalk", "threat", "grab", "touch", "grope", "chase", "harass", "lock", "drunk", "photo")
_c = {"n": -1, "vec": None, "clf": None, "rn": -1, "rf": None, "rvec": None}

def _seed():
    return [(r["text"], r["category"]) for r in csv.DictReader(open(SEED, encoding="utf-8"))]

def _model(rows):
    if _c["n"] != len(rows):
        data = _seed() + [(t, c) for t, c, _ in rows if c]
        vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        X = vec.fit_transform([d[0] for d in data])
        _c.update(n=len(rows), vec=vec, clf=LogisticRegression(max_iter=1000, C=5).fit(X, [d[1] for d in data]))
    return _c["vec"], _c["clf"]

def severity(text, rows):
    lab = [(t, s) for t, _, s in rows if s]
    if len(lab) >= 30 and len({s for _, s in lab}) >= 2:
        if _c["rn"] != len(rows):
            v = TfidfVectorizer(stop_words="english"); X = v.fit_transform([t for t, _ in lab])
            _c.update(rn=len(rows), rvec=v, rf=RandomForestClassifier(n_estimators=100, random_state=0).fit(X, [s for _, s in lab]))
        return str(_c["rf"].predict(_c["rvec"].transform([text]))[0]), "Random Forest trained on stored reports"
    t = text.lower()
    return ("High" if any(k in t for k in HIGH) else "Medium" if any(k in t for k in MED) else "Low"), "keyword rule (not enough reports to train a model)"

def classify(text, rows):
    vec, clf = _model(rows)
    v = vec.transform([text]); p = clf.predict_proba(v)[0]; i = int(p.argmax()); cat = str(clf.classes_[i]); conf = float(p[i])
    if conf < MIN_CONF or v.nnz == 0:
        return {"insufficient": True, "message": INSUFFICIENT, "disclaimer": DISCLAIMER}
    feats = vec.get_feature_names_out()
    contrib = sorted(((feats[j], float(clf.coef_[i][j] * v[0, j])) for j in v.nonzero()[1]), key=lambda x: -x[1])
    sev, method = severity(text, rows)
    return {"insufficient": False, "category": cat, "confidence": round(conf, 2), "factors": [w for w, c in contrib if c > 0][:5],
            "severity": sev, "severity_method": method, "next_steps": STEPS.get(cat, STEPS["Other safety concern"]) + [COMMON], "disclaimer": DISCLAIMER}

def parse_ll(s):
    m = re.search(r"(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)", s or "")
    return (float(m.group(1)), float(m.group(2))) if m else None

def analyze(events, reports):
    """events: [(ts_ms, lat, lng)], reports: [(ts_ms, location_text)]"""
    pts = [(la, ln) for _, la, ln in events if la is not None and ln is not None] + [p for _, t in reports if (p := parse_ll(t))]
    no = {"ok": False, "message": INSUFFICIENT}
    hs = no
    if len(pts) >= 10:
        k = min(5, len(pts) // 5); km = KMeans(n_clusters=k, n_init=10, random_state=0).fit(np.array(pts)); cnt = Counter(km.labels_.tolist())
        d = [{"lat": round(float(c[0]), 3), "lng": round(float(c[1]), 3), "count": cnt[i]} for i, c in enumerate(km.cluster_centers_) if cnt[i] >= 3]
        hs = {"ok": True, "data": sorted(d, key=lambda x: -x["count"])} if d else no
    days = [datetime.fromtimestamp(t / 1000, timezone.utc).date() for t in [e[0] for e in events] + [r[0] for r in reports]]
    an, tr = no, no
    if days and (max(days) - min(days)).days >= 13:
        n = (max(days) - min(days)).days + 1; cnt = Counter(days); arr = np.array([cnt.get(min(days).fromordinal(min(days).toordinal() + i), 0) for i in range(n)])
        pred = IsolationForest(random_state=0, contamination="auto").fit_predict(arr.reshape(-1, 1))
        an = {"ok": True, "data": [{"date": str(min(days).fromordinal(min(days).toordinal() + i)), "count": int(arr[i])} for i in range(n) if pred[i] == -1 and arr[i] > arr.mean()]}
        w = (n + 6) // 7
        if w >= 6:
            wk = np.array([sum(arr[i * 7:(i + 1) * 7]) for i in range(w)]); lr = LinearRegression().fit(np.arange(w).reshape(-1, 1), wk)
            tr = {"ok": True, "data": {"slope": round(float(lr.coef_[0]), 2), "next_week": max(0, round(float(lr.predict([[w]])[0]), 1))}}
    return {"hotspots": hs, "anomalies": an, "trend": tr, "disclaimer": DISCLAIMER}
