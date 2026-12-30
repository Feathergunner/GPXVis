#!usr/bin/python
# -*- coding: utf-8 -*-import string

from flask import Blueprint, current_app, render_template, request, jsonify, abort, send_file
import os
import threading

from src.database import DatabaseHandler as DBH
from src.database.Activity import Activity
from src.database.DBinit import db
from src import ActivityUploader as AU

bp_database = Blueprint("database", __name__)
# Each maintenance action reports its own worker.
maintenance_jobs = {}


@bp_database.route("/database")
def database():
	_athletes = DBH.get_all_athletes()
	_activity_types = DBH.get_all_activitytypes()
	_defaults = DBH.get_default_settings()

	return render_template(
		"database.html",
		athletes=_athletes,
		activity_types=_activity_types,
		activity_years=DBH.get_activity_years(),
		recordtypes=DBH.get_recordtypes_by_(),
		default_setting=_defaults)

@bp_database.route("/api/database/delete_athletes", methods=["POST"])
def delete_athletes():
	athlete_ids = request.get_json().get("athlete_ids", "")
	DBH.delete_athletes(athlete_ids)
	return {
		"status": "ok"
	}

@bp_database.route("/api/database/delete_types", methods=["POST"])
def delete_types():
	activity_type_ids = request.get_json().get("activity_type_ids", "")
	DBH.delete_types(activity_type_ids)
	return {
		"status": "ok"
	}

@bp_database.route("/api/database/delete_recordtypes", methods=["POST"])
def delete_recordtypes():
	recordtype_ids = request.get_json().get("recordtype_ids", "")
	DBH.delete_recordtypes([int(rt_id) for rt_id in recordtype_ids])
	return {
		"status": "ok"
	}

@bp_database.route("/api/database/delete_activities", methods=["POST"])
def delete_activities():
	activity_ids = request.get_json().get("activity_ids", "")
	DBH.delete_activities(activity_ids)
	return {
		"status": "ok"
	}

@bp_database.route("/api/database/reinitialize_records", methods=["POST"])
def reinitialize_records():
	app = current_app._get_current_object()
	ar = AU.ActivityReinitializer(app)
	maintenance_jobs["reinitialize_records"] = ar
	ar.start_progress()
	thread = threading.Thread(target=ar.run_with_progress, args=(ar.recompute_records,), daemon=True)
	thread.start()
	return jsonify({"status": "ok", "current_task": "ReinitializeActivities", "current_status": "started", "total_progress": 0})

@bp_database.route("/api/database/regenerate_previews", methods=["POST"])
def regenerate_previews():
	app = current_app._get_current_object()
	ar = AU.ActivityReinitializer(app)
	maintenance_jobs["regenerate_previews"] = ar
	ar.start_progress()
	thread = threading.Thread(target=ar.run_with_progress, args=(ar.regenerate_previews,), daemon=True)
	thread.start()
	return jsonify({"status": "ok", "current_task": "ReinitializeActivities", "current_status": "started", "total_progress": 0})

@bp_database.route("/api/database/progress/<action>")
def get_maintenance_progress(action):
	job = maintenance_jobs.get(action)
	if job is None:
		return jsonify({"current_task": "ReinitializeActivities", "current_status": "stopped", "total_progress": 0})
	return jsonify(job.get_progress_dict())


@bp_database.route("/api/database/rename_activities", methods=["POST"])
def rename_activities():
	data = request.get_json()
	activity_ids = data.get("activity_ids", "")
	new_name = data.get("new_name", "")
	DBH.rename_activities(activity_ids, new_name)
	return {
		"status": "ok"
	}

@bp_database.route("/api/database/get_activities_table", methods=["POST"])
def get_activities_table():
	data = request.get_json()
	activities = DBH.get_activities_from_query(data, data.get("consider_gps", ""))

	return render_template(
		"components/activity_table.html",
		activities = activities,
		addselectioncheckbox = data.get("add_checkbox", ""),
		defaultchecked = data.get("default_checked", "")
	)

@bp_database.route("/api/database/get_activities", methods=["POST"])
def get_activities():
	data = request.get_json()
	activities = DBH.get_activities_from_query(data, False)
	return jsonify(activities)

@bp_database.route("/api/database/get_activity_and_records_by_activity_id", methods=["POST"])
def get_activity_and_records_by_activity_id():
	'''
	Assumes the passed id is valid: does not check for exepctions or empty returns.
	'''
	requested_id = request.get_json().get("activity_id", "")
	activity = DBH.get_activities_by_ids([requested_id])[0]
	records = [record.to_dict() for record in DBH.get_recorddata_by_(activity_ids=[activity.id])]
	return jsonify({"activity" : activity.to_dict(), "records" : records})

@bp_database.route("/api/database/activity/<int:activity_id>/preview_image")
def get_activity_preview_image(activity_id):
	activity = db.session.get(Activity, activity_id)
	if activity is None or not activity.imagepath_preview:
		abort(404)

	image_path = os.path.realpath(activity.imagepath_preview)
	if not os.path.isfile(image_path):
		abort(404)
	return send_file(image_path)

@bp_database.route("/api/database//get_activities_at_coordinate", methods=["POST"])
def get_activities_at_coordinate():
	data = request.get_json()
	activities = DBH.get_activities_from_query(data, True)
	return jsonify(activities)

@bp_database.route("/api/database/get_all_athletes_from_db", methods=["POST"])
def get_all_athletes_from_db():
	return jsonify(DBH.get_all_athletes())

@bp_database.route("/api/database/get_all_types_from_db", methods=["POST"])
def get_all_activitytypes_from_db():
	return jsonify(DBH.get_all_activitytypes())

@bp_database.route("/api/database/create_record_category", methods=["POST"])
def create_record_category():
	data = request.get_json()
	for activity_type in data.get("recordActivityType", ""):
		DBH.add_recordtype(
			activity_type,
			data.get("recordDistance", ""),
			data.get("recordName", ""))
	return {
		"status": "ok"
	}
