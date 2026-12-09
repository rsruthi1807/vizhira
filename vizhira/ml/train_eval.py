import csv, os
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.model_selection import cross_val_score, StratifiedKFold

rows = list(csv.DictReader(open(os.path.join(os.path.dirname(__file__), "datasets", "starter_phrases.csv"), encoding="utf-8")))
X, y = [r["text"] for r in rows], [r["category"] for r in rows]
m = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), stop_words="english"), LogisticRegression(max_iter=1000, C=5))
s = cross_val_score(m, X, y, cv=StratifiedKFold(3, shuffle=True, random_state=0))
print(f"{len(X)} samples, 3-fold accuracy: {s.mean():.2f} (+/- {s.std():.2f})")
print("Small demo seed: accuracy will improve only with a larger, properly sourced dataset.")
