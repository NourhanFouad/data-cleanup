"""Messy table in, clean table out, with every rejected row listed."""

import os
from pathlib import Path

from flask import Flask, Response, flash, redirect, render_template, request, url_for

from .clean import clean_table, read_table, to_csv

STATE = {}


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "demo-key-not-for-production"),
        MAX_ROWS=20000,
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.instance_path, exist_ok=True)

    @app.get("/")
    def index():
        return render_template("index.html", result=STATE.get("result"), filename=STATE.get("filename"))

    @app.post("/clean")
    def upload():
        upload_file = request.files.get("file")
        keep_duplicates = bool(request.form.get("keep_duplicates"))
        if upload_file is None or not upload_file.filename:
            flash("Choose a CSV, Excel or PDF file first.", "error")
            return redirect(url_for("index"))
        payload = upload_file.read()
        try:
            header, rows = read_table(upload_file.filename, payload)
            if len(rows) > app.config["MAX_ROWS"]:
                raise ValueError(f"That file has more than {app.config['MAX_ROWS']} rows.")
            result = clean_table(header, rows, keep_duplicates=keep_duplicates)
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("index"))
        result["filename"] = upload_file.filename
        result["skipped_duplicates"] = keep_duplicates
        STATE["result"] = result
        STATE["filename"] = upload_file.filename
        return redirect(url_for("index"))

    @app.get("/clean.csv")
    def download():
        result = STATE.get("result")
        if not result:
            return "Nothing cleaned yet", 404
        name = (result.get("filename") or "table").rsplit(".", 1)[0]
        return Response(
            to_csv(result), mimetype="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{name}-clean.csv"'},
        )

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5013)
