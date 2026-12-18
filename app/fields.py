"""A classifier that sorts job ads into job fields such as IT, marketing or sales.

The labels come from the job board: Arbeitnow gives many ads categories
("tags") such as "Online Marketing" or "System and Network Administration".
FIELDS below maps the common ones to seven broad fields. Ads without such a
tag, or with tags from two fields, get no label and are only predicted.

A logistic regression learns the fields from two kinds of features side by side:
the words of the ad (TF-IDF) and its meaning, the average of the embeddings of
its passages that are already stored for the search. It is compared with each
kind of feature alone and with always guessing the most common field, so that
the numbers mean something. Words alone and embeddings alone were about equally
good; together they were clearly better (see the README).

The test is a 5-fold cross-validation, split by company: all ads of one company
are either in training or in testing. Companies often post the same job several
times, and a copy in both parts would make the results look better than they are.

Usage:
  python -m app.fields          evaluate, then train on all labelled ads and save the model
  python -m app.fields --check  only evaluate
"""

import sys
from collections import Counter
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import psycopg
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegressionCV
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline, make_union
from sklearn.preprocessing import FunctionTransformer

from app.db import connect

MODEL_FILE = Path(__file__).parent / "models" / "job_fields.joblib"
FOLDS = 5
SEED = 0  # the same split every time, so that results can be compared

# Which tags of the job board belong to which field. Tags that say nothing
# about the field ("Remote", company names, "Vollzeit") are left out. Some are
# ambiguous: "Entwicklung" is mostly software, but also mechanical design.
FIELDS = {
    "it": [
        "System and Network Administration", "Software Development", "Development", "Entwicklung",
        "SAP/ERP Consulting", "Data Scientist", "IT Security", "Data Processing", "Data Engineer",
        "IT", "Helpdesk", "AI Engineering", "Web Development", "Information technology",
        "Software Engineering", "Infrastructure & DevOps", "Computer Software",
        "Internet and software", "IT & Digitalisierung", "Applications Administration",
        "Business Intelligence", "Embedded Systems", "Firmware Development", "DevOps",
        "Technology & Data",
    ],
    "marketing": [
        "Social Media Manager", "Online Marketing", "Graphic Arts and Communication Design",
        "Marketing", "Marketing Assistant", "Marketing and Communication", "Marketing Manager",
        "Media", "Screen and Web Design", "Trade Marketing", "Public Relations",
        "Corporate Communication", "Direct Marketing", "Kommunikation", "Content Creation",
        "Marketing and Advertising", "Creative", "Market Research",
    ],
    "sales": [
        "Sales", "Customer Service", "Field Sales", "Business Development", "Sales Engineer",
        "Client Teams", "Vertrieb", "Account Management", "Core Cluster Sales",
    ],
    "management": [
        "Project Management", "Management", "Team Leader", "Consulting", "Product Management",
        "Operations", "Business Operations", "Process Management", "Directors",
        "Chief Executives", "Business Consulting", "Business Analyst", "Product",
        "Projektsteuerung", "Projectlead & Business Analyst",
    ],
    "finance": [
        "Finance", "Controlling", "Private Banking", "Accounts Receivable", "Compliance", "Asset",
        "Fund Management", "Accounting", "Buchhaltung", "M&A", "Auditor",
    ],
    "engineering": [
        "Engineering", "Quality Management", "Inspection",
        "Power Engineering and Environmental Engineering", "Process Engineering",
        "Automation Engineering", "Automotive Engineering", "Installation PV", "Quality",
    ],
    "hr": [
        "Personnel Specialist", "Recruitment and Selection", "People", "Training",
        "Compensation and Benefits",
    ],
}
TAG_FIELD = {tag: field for field, tags in FIELDS.items() for tag in tags}


def field_from_tags(tags: list[str]) -> str | None:
    """The field of an ad's tags, or None if they name no field or several."""
    fields = {TAG_FIELD[tag] for tag in tags if tag in TAG_FIELD}
    return fields.pop() if len(fields) == 1 else None


def load_ads(conn: psycopg.Connection) -> list[dict]:
    """All stored ads with their vector: the normalised average of their passages."""
    rows = conn.execute(
        """
        SELECT jobs.id, title, company, description, tags, avg(embedding)
        FROM jobs JOIN chunks ON chunks.job_id = jobs.id
        GROUP BY jobs.id
        ORDER BY jobs.id
        """
    ).fetchall()
    ads = []
    for job_id, title, company, description, tags, vector in rows:
        vector = vector.to_numpy()
        ads.append({"id": job_id, "title": title, "company": company,
                    "text": f"{title}\n{description}", "tags": tags,
                    "vector": vector / np.linalg.norm(vector), "field": field_from_tags(tags)})
    return ads


# The models get each ad as a pair (text, vector). Each one picks what it uses.
def texts_of(pairs: list) -> list[str]:
    return [text for text, _ in pairs]


def vectors_of(pairs: list) -> np.ndarray:
    return np.array([vector for _, vector in pairs])


# Weaker or stronger regularisation. Each model chooses one by a cross-validation
# inside its training data, so the test ads never influence the choice.
ALPHAS = [1.0, 0.25, 0.0625]


def classifier() -> LogisticRegressionCV:
    # "balanced" gives the small fields (HR has few ads) as much weight as IT.
    return LogisticRegressionCV(alphas=ALPHAS, cv=4, scoring="accuracy", class_weight="balanced",
                                max_iter=3000)


def words() -> TfidfVectorizer:
    return make_pipeline(FunctionTransformer(texts_of), TfidfVectorizer(sublinear_tf=True, min_df=2))


METHODS = {
    # The floor every model has to beat.
    "most_frequent": lambda: DummyClassifier(strategy="most_frequent"),
    # Only the words of the ad.
    "words": lambda: make_pipeline(words(), classifier()),
    # Only the meaning, from the embeddings that the search already uses.
    "embeddings": lambda: make_pipeline(FunctionTransformer(vectors_of), classifier()),
    # Both side by side: the final model.
    "combined": lambda: make_pipeline(make_union(words(), FunctionTransformer(vectors_of)), classifier()),
}
FINAL = "combined"

# Below this probability, an ad counts as "other" instead of getting a field.
# The seven fields come from office jobs. A nurse or a cook fits none of them,
# and the model was unsure about such ads (0.21 to 0.32 for the made-up ones),
# while clear cases got 0.5 and more. The test report shows what it costs.
MIN_CONFIDENCE = 0.33
OTHER = "other"


def pairs_of(ads: list[dict]) -> list[tuple[str, np.ndarray]]:
    return [(ad["text"], ad["vector"]) for ad in ads]


def cross_validate(ads: list[dict]) -> dict:
    """Out-of-fold predictions of each method, and their scores."""
    labelled = [ad for ad in ads if ad["field"]]
    labels = np.array([ad["field"] for ad in labelled])
    pairs = pairs_of(labelled)
    folds = StratifiedGroupKFold(n_splits=FOLDS, shuffle=True, random_state=SEED)
    predicted = {name: np.empty(len(labels), dtype=object) for name in METHODS}
    confidence = np.empty(len(labels))  # of the final model
    for number, (train_part, test_part) in enumerate(
            folds.split(labels, labels, groups=[ad["company"] for ad in labelled]), 1):
        print(f"  Part {number} of {FOLDS}", flush=True)
        for name, make in METHODS.items():
            model = make().fit([pairs[i] for i in train_part], labels[train_part])
            predicted[name][test_part] = model.predict([pairs[i] for i in test_part])
            if name == FINAL:
                confidence[test_part] = model.predict_proba([pairs[i] for i in test_part]).max(axis=1)

    fields = list(FIELDS)
    return {
        "date": date.today().isoformat(),
        "ads": len(ads),
        "labelled": len(labelled),
        "per_field": {field: int((labels == field).sum()) for field in fields},
        "methods": {
            name: {"accuracy": round(accuracy_score(labels, guess), 3),
                   "macro_f1": round(f1_score(labels, guess, average="macro", labels=fields,
                                              zero_division=0), 3)}
            for name, guess in predicted.items()
        },
        "f1_per_field": dict(zip(fields, np.round(f1_score(
            labels, predicted[FINAL], average=None, labels=fields), 3).tolist())),
        # Rows: the field from the tags; columns: the field the model chose.
        "confusion": confusion_matrix(labels, predicted[FINAL], labels=fields).tolist(),
        # What MIN_CONFIDENCE costs: the share of ads that still get a field,
        # and how often that field is right.
        "confident": {
            "threshold": MIN_CONFIDENCE,
            "share": round(float((confidence >= MIN_CONFIDENCE).mean()), 3),
            "accuracy": round(accuracy_score(labels[confidence >= MIN_CONFIDENCE],
                                             predicted[FINAL][confidence >= MIN_CONFIDENCE]), 3),
        },
    }


def train(ads: list[dict]):
    """The final model, trained on all labelled ads."""
    labelled = [ad for ad in ads if ad["field"]]
    return METHODS[FINAL]().fit(pairs_of(labelled), [ad["field"] for ad in labelled])


def save(model, report: dict, path: Path = MODEL_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "report": report}, path)


def load(path: Path = MODEL_FILE) -> dict | None:
    """The saved model and its test report, or None before the first training."""
    return joblib.load(path) if path.is_file() else None


def predict(model, pairs: list[tuple[str, np.ndarray]]) -> list[str]:
    """The field of each ad, given as (title and description, vector).

    "other" if the model isn't confident enough (MIN_CONFIDENCE).
    """
    if not pairs:
        return []
    probabilities = model.predict_proba(pairs)
    return [str(model.classes_[row.argmax()]) if row.max() >= MIN_CONFIDENCE else OTHER
            for row in probabilities]


def print_report(report: dict) -> None:
    print(f"Ads: {report['ads']}, with a field from their tags: {report['labelled']}")
    print("  " + ", ".join(f"{field} {count}" for field, count in report["per_field"].items()))
    print(f"\n{FOLDS}-fold cross-validation, split by company:")
    for name, scores in report["methods"].items():
        print(f"  {name:14} accuracy {scores['accuracy']:.3f}   macro F1 {scores['macro_f1']:.3f}")
    print(f"\nF1 per field ({FINAL}):")
    for field, score in report["f1_per_field"].items():
        print(f"  {field:12} {score:.3f}")
    fields = list(FIELDS)
    print("\nConfusion (rows: field from tags, columns: predicted):")
    print("             " + " ".join(f"{field[:5]:>6}" for field in fields))
    for field, row in zip(fields, report["confusion"]):
        print(f"  {field:11}" + " ".join(f"{count:6}" for count in row))
    confident = report["confident"]
    print(f"\nWith a minimum probability of {confident['threshold']}: {confident['share']:.1%} of the ads "
          f"get a field, and {confident['accuracy']:.1%} of those fields are right.")


def main(arguments: list[str]) -> None:
    with connect() as conn:
        stored = load_ads(conn)
    print(f"Testing {len(METHODS)} methods. This takes a few minutes.")
    result = cross_validate(stored)
    print_report(result)
    if "--check" in arguments:
        return
    save(train(stored), result, MODEL_FILE)
    print(f"\nTrained on all {result['labelled']} labelled ads and saved {MODEL_FILE}")
    unlabelled = [ad for ad in stored if not ad["field"]]
    guesses = Counter(predict(load(MODEL_FILE)["model"], pairs_of(unlabelled)))
    print(f"Predicted fields of the {len(unlabelled)} ads without a label: {dict(guesses)}")


if __name__ == "__main__":
    # Run main() of the imported module app.fields, not of this "__main__" copy.
    # The saved model refers to texts_of and vectors_of by their module. Saved
    # from "__main__", no other program could load it.
    from app import fields
    fields.main(sys.argv[1:])
