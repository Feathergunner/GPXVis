#!usr/bin/python
# -*- coding: utf-8 -*-import string

from flask import Blueprint, current_app, render_template, request, jsonify, abort
from io import BytesIO

from src.database import DatabaseHandler as DBH
from src import ActivityUploader as AU
from src import job_state

bp_upload = Blueprint("upload", __name__)

@bp_upload.route("/upload")
def upload():
	_athletes = DBH.get_all_athletes()
	_defaults = DBH.get_default_settings()

	return render_template(
		"upload.html",
		athletes=_athletes,
		default_setting=_defaults)

@bp_upload.route("/api/upload/add_athlete", methods=["POST"])
def add_athlete():
	athlete_name = request.get_json().get("name", "")
	DBH.add_athlete(athlete_name)
	return {
		"status": "ok"
	}

@bp_upload.route("/api/upload/uploadGPX", methods=["POST"])
def upload_gpx():
	files = [BytesIO(upload.read()) for upload in request.files.getlist("files")]
	athlete_id = int(request.form["athlete_id"])

	app = current_app._get_current_object()
	au = AU.ActivityUploader(files, athlete_id, app)
	if not job_state.start_job(au, au.upload_activities):
		abort(409, "A job is already running.")
	return jsonify({
		"current_task": "UploadActivities",
		"current_status": "started",
		"total_progress": 0
	})


@bp_upload.route("/api/upload/progress")
def get_upload_progress():
	job = job_state.current_job
	if job is None:
		return jsonify({"current_task": "UploadActivities", "current_status": "stopped", "total_progress": 0})
	return jsonify(job.get_progress_dict())
