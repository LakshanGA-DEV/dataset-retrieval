import json
import re

import httpx
import pytest

from datafindr.queries import MAX_QUERIES, build_queries
from datafindr.schemas import Refinement, SearchRequest, Understanding
from datafindr.understanding.engine import apply_refinement, rule_based, understand
from datafindr.understanding.llm import interpret_with_llm


def test_example_from_the_specification():
    project = rule_based("Predicting Student Academic Performance Using Machine Learning")
    assert project.domain.value == "Education"
    assert project.task.value == "classification"
    assert "regression" in project.alternative_tasks
    assert project.modality.value == "tabular"
    assert {"attendance", "study hours", "previous grades"} <= set(project.input_features.value)
    assert project.target.value == "final grade"


@pytest.mark.parametrize(
    ("title", "task", "modality"),
    [
        ("Object Detection for Autonomous Driving", "object_detection", "image"),
        ("Abstractive Text Summarization of Legal Contracts", "summarization", "text"),
        ("Customer Segmentation using K-Means", "clustering", "tabular"),
        ("Electricity Load Forecasting", "forecasting", "time_series"),
        ("Speech Recognition for Tamil", "speech_recognition", "audio"),
        ("Real-Time Sign Language Recognition", "classification", "image"),
        # Names of methods are not goals, and some reveal the kind of data.
        ("Heart Disease Prediction using Logistic Regression", "classification", "tabular"),
        ("Road Pothole Detection using YOLOv8", "object_detection", "image"),
        ("Brain Tumor Segmentation with U-Net", "image_segmentation", "image"),
        ("Time Series Classification of ECG Signals", "classification", "time_series"),
        ("Predicting Laptop Prices", "regression", "tabular"),
        ("Crop Recommendation System", "classification", "tabular"),
        ("Wildfire Detection from Camera Footage", "classification", "video"),
    ],
)
def test_task_and_modality(title, task, modality):
    project = rule_based(title)
    assert project.task.value == task
    assert project.modality.value == modality


def test_unknown_subject_stays_unknown_but_searchable():
    project = rule_based("Andean Quipu Knots")
    for name in ("domain", "task", "modality", "target", "geography", "time_period", "min_rows"):
        attribute = getattr(project, name)
        assert attribute.value is None and attribute.confidence == "unknown", name
    assert build_queries(project)[0].text == "andean quipu knots"
    assert any("not clear" in text for text in project.assumptions)


def test_the_specific_subject_comes_first():
    def subjects(title):
        return [concept.name for concept in rule_based(title).concepts]

    assert subjects("Music Recommendation System")[0] == "music"
    assert subjects("Heart Disease Prediction") == ["heart disease"]
    assert subjects("Parkinson's Disease Detection from Voice")[0] == "neurological disease"
    assert "s" not in subjects("Parkinson's Disease Detection from Voice")
    assert subjects("Anomaly Detection in Network Traffic") == ["network intrusion"]


@pytest.mark.parametrize(
    ("title", "place"),
    [
        ("Air Quality Analysis in Indian Cities", "India"),
        ("Traffic Accidents in the US", "United States"),
        ("Traffic Accidents in the UK", "United Kingdom"),
        ("Please Help Us Find Data", None),
        ("Turkey Breed Identification from Images", None),
        ("Inflation in Turkey", "Turkey"),
        ("German to English Translation", None),
        ("European Electricity Prices", "Europe"),
        ("Schools in New York", "New York"),
    ],
)
def test_places(title, place):
    assert rule_based(title).geography.value == place


def test_stated_facts_are_marked_as_stated():
    project = rule_based(
        "Crop Yield in Tamil Nadu 2010-2020", "We need at least 5,000 rows of district-wise data."
    )
    assert project.geography.value == "Tamil Nadu" and project.geography.confidence == "stated"
    assert project.time_period.value == "2010–2020"
    assert project.min_rows.value == 5000
    assert project.granularity.value == "per district"


def test_output_matches_the_schema():
    project = rule_based("Titanic Survival Prediction")
    assert Understanding.model_validate_json(project.model_dump_json()) == project


def test_refinement_replaces_only_given_fields():
    project = rule_based("House Price Prediction")
    changed = apply_refinement(project.model_copy(deep=True), Refinement(geography="India", min_rows=1000))
    assert changed.geography.value == "India" and changed.geography.confidence == "stated"
    assert changed.domain == project.domain


@pytest.mark.parametrize("title", ["!!! 123", "ab"])
def test_invalid_titles_are_rejected(title):
    with pytest.raises(ValueError):
        SearchRequest(title=title)


def test_queries_are_varied_unique_and_bounded():
    queries = build_queries(rule_based("House Price Prediction in California Using Random Forest"))
    texts = [q.text for q in queries]
    assert len(texts) == len(set(texts)) <= MAX_QUERIES
    assert {"title", "synonym"} <= {q.kind for q in queries}
    assert any("california" in text for text in texts)


def llm(content, status=200):
    def handler(request):
        assert request.headers["authorization"] == "Bearer secret"
        return httpx.Response(status, json={"choices": [{"message": {"content": content}}]})

    return httpx.MockTransport(handler)


@pytest.fixture
def llm_settings(settings):
    return settings.model_copy(
        update={
            "llm_base_url": "https://llm.test/v1",
            "llm_model": "test-model",
            "llm_api_key": type(settings).model_validate({"llm_api_key": "secret"}).llm_api_key,
        }
    )


async def test_valid_model_answer_is_merged(llm_settings):
    request = SearchRequest(title="Coral bleaching in 2020")
    answer = json.dumps(
        {
            "domain": "Marine biology",
            "task": "classification",
            "time_period": "1999",
            "concepts": [{"name": "reef", "terms": ["coral reef"], "weight": 0.9}],
        }
    )
    result = await interpret_with_llm(request, rule_based(request.title), llm_settings, llm(answer))
    assert result.domain.value == "Marine biology" and result.domain.confidence == "inferred"
    assert result.time_period.value == "2020", "facts from the text win over the model"
    assert "reef" in [c.name for c in result.concepts]


@pytest.mark.parametrize(
    "content", ["not json", '{"task": "mind_reading"}', '{"concepts": [{"name": "x", "weight": 9}]}']
)
async def test_invalid_model_answer_is_discarded(llm_settings, content):
    request = SearchRequest(title="House Price Prediction")
    assert await interpret_with_llm(request, rule_based(request.title), llm_settings, llm(content)) is None


async def test_model_outage_falls_back_to_rules(settings):
    broken = settings.model_copy(
        update={"llm_base_url": "http://127.0.0.1:9", "llm_model": "x", "llm_timeout_seconds": 1}
    )
    project = await understand(SearchRequest(title="House Price Prediction"), broken)
    assert project.engine == "rules-v1" and project.domain.value == "Real estate"


@pytest.mark.parametrize(
    ("title", "field", "value"),
    [
        ("Deep RL for Stock Trading and Portfolio Optimization", "task", "reinforcement_learning"),
        ("RL-Based Smart Irrigation System", "task", "reinforcement_learning"),
        ("Deep Q-Network Based Game Playing Agent", "task", "reinforcement_learning"),
        ("Medical Chatbot for Symptom Checking", "domain", "Healthcare"),
        ("Medical Chatbot for Symptom Checking", "modality", "text"),
        ("Phishing Email Detection", "domain", "Cybersecurity"),
        ("Phishing Email Detection", "modality", "text"),
        ("Phishing Website Detection", "modality", "tabular"),
        ("Difficulty Adjustment for Video Games", "domain", "Games"),
        ("Next-Word Prediction for Mobile Keyboards", "task", "text_generation"),
        ("Sarcasm Detection in Social Media Text", "task", "classification"),
        ("Scene Text Detection", "task", "object_detection"),
        ("User Authentication using Machine Learning", "domain", "Cybersecurity"),
        ("Machine Failure Prediction", "domain", "Engineering"),
        ("Named Entity Recognition for Drug Extraction", "modality", "text"),
        ("Image Captioning using CNN and Transformers", "task", "text_generation"),
    ],
)
def test_titles_as_students_write_them(title, field, value):
    assert getattr(rule_based(title), field).value == value


def test_method_names_do_not_become_search_words():
    names = {concept.name for concept in rule_based("Deep RL-Based Traffic Signal Control").concepts}
    assert not any(re.search(r"\brl\b", name) for name in names)


@pytest.mark.parametrize(
    ("title", "field", "value"),
    [
        ("Cost Prediction by Country", "task", "regression"),
        ("Counting Vehicles in Parking Lots", "task", "object_detection"),
        ("ICU Readmission Prediction", "domain", "Healthcare"),
        ("Predicting the NBA Champion", "domain", "Sports"),
        ("Food Insecurity in Rural Communities", "domain", "Social sciences"),
        ("Food Recognition from Photos", "domain", "Computer vision"),
        ("Algorithmic Trading Strategy", "domain", "Finance and economics"),
        ("Fake News Detection for Nigerian Online Platforms", "geography", "Nigeria"),
        ("Speech Recognition for Regional Indian Languages", "geography", None),
        ("American Sign Language Recognition", "geography", None),
        ("German to English Translation", "geography", None),
        ("Indian News Classification", "geography", "India"),
        ("Sentiment-Aware Book Recommendation System", "task", "recommendation"),
        ("Crop Recommendation System", "task", "classification"),
        ("Mental Health Classification Using Natural Language Processing", "modality", "text"),
    ],
)
def test_subjects_and_places_from_real_project_lists(title, field, value):
    assert getattr(rule_based(title), field).value == value
