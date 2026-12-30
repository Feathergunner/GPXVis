#!usr/bin/python
# -*- coding: utf-8 -*-import string

from flask import Blueprint, current_app, render_template, request, jsonify
from io import BytesIO
import threading

from src.database import DatabaseHandler as DBH
from src import ActivityUploader as AU

bp_upload = Blueprint("upload", __name__)

global current_job
current_job = None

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
	global current_job
	files = [BytesIO(upload.read()) for upload in request.files.getlist("files")]
	athlete_id = int(request.form["athlete_id"])

	app = current_app._get_current_object()
	au = AU.ActivityUploader(files, athlete_id, app)
	current_job = au
	current_job.start_progress()
	thread = threading.Thread(target=au.run_with_progress, args=(au.upload_activities,))
	thread.start()
	return jsonify({
		"current_task": "UploadActivities",
		"current_status": "started",
		"total_progress": 0
	})


@bp_upload.route("/api/upload/progress")
def get_upload_progress():
	if current_job is None:
		return jsonify({"current_task": "UploadActivities", "current_status": "stopped", "total_progress": 0})
	return jsonify(current_job.get_progress_dict())
