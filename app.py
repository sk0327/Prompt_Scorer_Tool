"""Web app. Local:  python app.py      Production:  gunicorn app:app"""
import os
import sys
from functools import lru_cache
from pathlib import Path

from flask import Flask, Response, jsonify, render_template, request

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "src"))
from pqs import model_checks, service, understand  # noqa: E402

app = Flask(__name__, template_folder="web/templates", static_folder="web/static")
app.config["MAX_CONTENT_LENGTH"] = 1_500_000
CONFIG = service.read_json(ROOT / "config" / "thresholds.json")


@lru_cache(maxsize=3)
def stored(split: str) -> list[dict]:
    """The files do not change while the server runs, so read each split once."""
    return service.load_split(ROOT, split)


@lru_cache(maxsize=1)
def library() -> understand.Library:
    return understand.Library([(i["code"], i["data"]) for i in stored("dev")], service.read_json(ROOT / "config" / "domain_words.json"))


def context(body: dict) -> tuple[list[dict], dict, str]:
    """The prompt sets a request is about, and the thresholds to use on them."""
    if body.get("upload"):
        items = service.load_upload(body["upload"], os.environ.get("PQS_ALLOW_UPLOAD_RULES") == "1")
        split = "upload"
    else:
        split = body.get("split", "dev")
        items = stored(split)
    if split == "holdout" and not body.get("confirm_holdout"):
        raise ValueError("holdout is the final test and needs confirmation")
    # thresholds stay fixed on holdout so nobody tunes against the final test
    config = service.with_overrides(CONFIG, None if split == "holdout" else body.get("overrides"))
    return items, config, split


def one(items: list[dict], code: str) -> dict:
    for item in items:
        if item["code"] == code:
            return item
    raise ValueError("unknown domain")


def body() -> dict:
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        raise ValueError("send a JSON object")
    return value


@app.errorhandler(ValueError)
@app.errorhandler(KeyError)
@app.errorhandler(TypeError)
@app.errorhandler(AttributeError)
def bad_request(error) -> tuple[Response, int]:
    message = str(error)
    if hasattr(error, "errors"):  # pydantic: say where and what
        message = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'file'}: {e['msg']}" for e in error.errors()[:3])
    return jsonify(error=message), 400


@app.errorhandler(413)
def too_large(error) -> tuple[Response, int]:
    return jsonify(error="That upload is too large (limit 1.5 MB)."), 413


@app.after_request
def headers(response) -> Response:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@app.get("/")
def index() -> str:
    return render_template("index.html")


@app.get("/healthz")
def healthz() -> Response:
    return jsonify(ok=True)


@app.get("/api/meta")
def meta() -> Response:
    return jsonify(config={k: CONFIG[k] for k in ("repetition", "spread", "similarity")},
                    human_min=CONFIG["gateway"].get("human_min", 3))


@app.post("/api/analyze")
def analyze() -> Response:
    b = body()
    items, config, split = context(b)
    result = service.analyze(items, config, bool(b.get("auto")), service.merge_replies(b.get("replies") or []))
    return jsonify(split=split, **result)


@app.post("/api/understand")
def understand_text() -> Response:
    b = body()
    return jsonify(understand.analyze(str(b.get("text", ""))[:20000], str(b.get("brief", ""))[:600], library(), CONFIG))


@app.post("/api/pairs")
def pairs() -> Response:
    b = body()
    items, config, split = context(b)
    if split == "holdout":
        raise ValueError("calibration is closed on holdout")
    return jsonify(service.pairs(one(items, b["code"]), config))


@app.post("/api/batches")
def batches() -> Response:
    b = body()
    items, _, _ = context(b)
    out = [{"name": f"{i['code']}_{n:02d}", "subject": i["data"].subject, "text": text}
           for i in items for n, text in enumerate(model_checks.batches(i["data"], CONFIG["gateway"].get("batch_size", 20)), 1)]
    return jsonify(batches=out)


@app.post("/api/rating-sample")
def rating_sample() -> Response:
    items, _, _ = context(body())
    return jsonify(prompts=service.rating_sample(items))


@app.post("/api/compare-ratings")
def compare() -> Response:
    b = body()
    return jsonify(service.compare_ratings(b.get("files") or [], service.merge_replies(b.get("replies") or [])))


@app.post("/api/dataset")
def dataset() -> Response:
    b = body()
    items, _, _ = context(b)
    item = one(items, b["code"])
    return jsonify(set=item["data"].model_dump(), labels=item["labels"])


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 8000)))
