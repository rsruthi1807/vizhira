# ML notes

`datasets/starter_phrases.csv` – 42 short example sentences (6 per category) **written for this project as a demonstration seed**.
They are NOT real incident data. For a serious deployment replace/extend them with a documented, properly sourced dataset
and record its source and licence here.

At run time the classifier also learns from the reports stored in the database (label = category the reporter chose).
`python ml/train_eval.py` prints a cross-validated accuracy on the starter file so you can show model evaluation.

Methods: TF-IDF + Logistic Regression (category), Random Forest (severity, only once 30+ labelled reports exist, otherwise a
transparent keyword rule), K-Means (hotspots), Isolation Forest (unusual days), Linear Regression (weekly trend).
All outputs are estimates from historical records, not proof of danger or safety.
