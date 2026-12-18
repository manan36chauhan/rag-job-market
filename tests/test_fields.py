"""Tests for the job field classifier, with made-up vectors and without a database."""

import runpy

import numpy as np

import app.fields

from app.fields import (FIELDS, MIN_CONFIDENCE, TAG_FIELD, cross_validate, field_from_tags, load,
                        pairs_of, predict, save, train)


def test_field_comes_from_the_tags():
    assert field_from_tags(["Online Marketing", "Remote"]) == "marketing"
    # Tags that say nothing about the field are ignored.
    assert field_from_tags(["Remote", "Vollzeit"]) is None
    # Tags from two fields: no label, the ad is only predicted.
    assert field_from_tags(["Sales", "Software Development"]) is None
    assert field_from_tags([]) is None


def test_every_tag_belongs_to_one_field():
    assert sum(len(tags) for tags in FIELDS.values()) == len(TAG_FIELD)


def made_up_ads(per_field=12, companies_per_field=6, seed=0):
    """Ads whose vectors lie near one point per field, as embeddings of similar texts do."""
    random = np.random.default_rng(seed)
    centres = {field: random.normal(size=16) for field in FIELDS}
    ads = []
    for field, tags in FIELDS.items():
        for number in range(per_field):
            vector = centres[field] + 0.3 * random.normal(size=16)
            ads.append({"id": len(ads), "title": f"{field} job", "company": f"{field}-{number % companies_per_field}",
                        "text": f"{field} Aufgaben im Bereich {field} und mehr", "tags": [tags[0]],
                        "vector": vector / np.linalg.norm(vector), "field": field})
    # An ad without a label is only predicted, never used for training or testing.
    ads.append({**ads[0], "id": len(ads), "company": "other", "tags": ["Remote"], "field": None})
    return ads


def test_cross_validation_beats_guessing_on_separable_data():
    report = cross_validate(made_up_ads())
    assert report["labelled"] == 12 * len(FIELDS)
    for method in ("words", "embeddings", "combined"):
        assert report["methods"][method]["accuracy"] > 0.9
    assert report["methods"]["most_frequent"]["accuracy"] < 0.3
    # Every labelled ad is counted once in the confusion matrix.
    assert sum(map(sum, report["confusion"])) == report["labelled"]


def test_trained_model_is_saved_and_predicts(tmp_path):
    ads = made_up_ads()
    model = train(ads)
    save(model, {"labelled": 84}, tmp_path / "model.joblib")
    saved = load(tmp_path / "model.joblib")
    assert saved["report"] == {"labelled": 84}
    assert predict(saved["model"], pairs_of(ads[:1])) == [ads[0]["field"]]
    assert predict(saved["model"], []) == []
    assert load(tmp_path / "missing.joblib") is None


def test_unsure_predictions_become_other():
    """An ad far from every field, like a nurse among office jobs, gets no field."""
    model = train(made_up_ads())
    unclear = np.mean([ad["vector"] for ad in made_up_ads()[:-1]], axis=0)
    assert predict(model, [("Pflegefachkraft im Nachtdienst", unclear / np.linalg.norm(unclear))]) == ["other"]


def test_report_shows_what_the_threshold_costs():
    confident = cross_validate(made_up_ads())["confident"]
    assert confident["threshold"] == MIN_CONFIDENCE
    assert 0 < confident["share"] <= 1 and confident["accuracy"] > 0.9


def test_saved_model_can_be_loaded_by_other_programs(monkeypatch, tmp_path, capsys):
    """Run like "python -m app.fields": the model must not refer to "__main__"."""
    class NoDatabase:
        def __enter__(self):
            return self

        def __exit__(self, *details):
            return False

    monkeypatch.setattr(app.fields, "connect", NoDatabase)
    monkeypatch.setattr(app.fields, "load_ads", lambda conn: made_up_ads())
    monkeypatch.setattr(app.fields, "MODEL_FILE", tmp_path / "model.joblib")
    monkeypatch.setattr("sys.argv", ["app.fields"])
    runpy.run_module("app.fields", run_name="__main__")

    assert b"__main__" not in (tmp_path / "model.joblib").read_bytes()
    assert "combined" in capsys.readouterr().out
