#!usr/bin/python
# -*- coding: utf-8 -*-import string

import os
from datetime import datetime

from flask import Blueprint, request, jsonify, send_file, abort

from src import AppInputManager as AIM
from src import job_state
from src.database import DatabaseHandler as DBH

#aim_bp = AIM.AppInputManagerBarPlot()
#aim_distance = AIM.AppInputManagerDistancePlot()

bp_plotter = Blueprint("plotting", __name__)

@bp_plotter.route("/api/plotting/runTourAnimation", methods=["POST"])
def runTourAnimation():
	data = request.get_json()
	activity_ids = data.get("activity_ids", "")

	# Configure a fresh job so concurrent requests cannot mutate the current one.
	aim_ta = AIM.AppInputManagerTourAnimation()
	aim_ta.set_activities(DBH.get_activities_by_ids(activity_ids))
	aim_ta.set_zoom(data.get("mapzoom", ""))
	#aim_ta.set_color_axis(int(data.get("color_key", "")))
	aim_ta.set_animation_settings(int(data.get("animation_speedup", "")), int(data.get("animation_fps", "")), bool(data.get("animation_zoom_in", "")))
	aim_ta.set_filename_prefix(data.get("filename", ""))
	
	if not job_state.start_job(aim_ta, aim_ta.run_animation_builder):
		abort(409, "A job is already running.")
	return jsonify({
		"current_task": "TourAnimation",
		"current_status": "started",
		"total_progress": 0
	})

@bp_plotter.route("/api/plotting/runMapPlotter", methods=["POST"])
def run_MapPlotter():
	data = request.get_json()

	activity_ids = data.get("activity_ids", "")
	mapzoom = data.get("mapzoom", "")
	filename = data.get("filename", "")

	aim_rmap = AIM.AppInputManagerRouteMap()
	aim_rmap.set_activities(DBH.get_activities_by_ids(activity_ids))
	aim_rmap.set_zoom(int(mapzoom))
	aim_rmap.set_filename_prefix(filename)
	
	if not job_state.start_job(aim_rmap, aim_rmap.run_plotter):
		abort(409, "A job is already running.")
	return jsonify({
		"current_task": "MapPlotter",
		"current_status": "started",
		"total_progress": 0
	})

@bp_plotter.route("/api/plotting/runDataPlotter", methods=["POST"])
def run_DataPlotter():
	data = request.get_json()
	activity_ids = data.get("activity_ids", "")
	filename = data.get("filename", "")

	aim_ad = AIM.AppInputManagerActivityData()
	aim_ad.set_activities(DBH.get_activities_by_ids(activity_ids))
	aim_ad.set_key_x(int(data.get("axis_x", "")))
	aim_ad.set_key_y(int(data.get("axis_y", "")))
	aim_ad.set_color_axis(int(data.get("color_key", "")))
	aim_ad.set_filename_prefix(filename)

	if not job_state.start_job(aim_ad, aim_ad.run_plotter):
		abort(409, "A job is already running.")
	return jsonify({
		"current_task": "DataPlotter",
		"current_status": "started",
		"total_progress": 0
	})

@bp_plotter.route("/api/plotting/runBarPlotter", methods=["POST"])
def run_BarPlotter():
	return jsonify({
		"current_task": "Nothing",
		"current_status": "stopped",
		"total_progress": 0
	})

	#data = request.get_json()
	#activity_ids = data.get("activity_ids", "")
	#filename = data.get("filename", "")
#
	#aim_bp.set_activities(DBH.get_activities_by_ids(activity_ids))
	#aim_bp.set_filename_prefix(filename)
#
	#if not job_state.start_job(aim_bp, aim_bp.run_plotter):
	#	abort(409, "A job is already running.")
	#return jsonify({
	#	"current_task": "BarPlotter",
	#	"current_status": "started",
	#	"total_progress": 0
	#})

@bp_plotter.route("/api/plotting/runDistancePlotter", methods=["POST"])
def run_DistancePlotter():
	return jsonify({
		"current_task": "Nothing",
		"current_status": "stopped",
		"total_progress": 0
	})
	#data = request.get_json()
	#aim_distance.set_activities(DBH.get_activities_by_ids(data.get("activity_ids", [])))
	#aim_distance.set_filename_prefix(data.get("filename", ""))
	#date_min = datetime.fromisoformat(data["date_min"]).date() if data.get("date_min") else None
	#date_max = datetime.fromisoformat(data["date_max"]).date() if data.get("date_max") else None
	#aim_distance.set_date_range(date_min, date_max)
	#if not job_state.start_job(aim_distance, aim_distance.run_plotter):
	#	abort(409, "A job is already running.")
	#return jsonify({
	#	"current_task": "DistancePlotter",
	#	"current_status": "started",
	#	"total_progress": 0
	#})

@bp_plotter.route("/api/plotting/runRecordPlotter", methods=["POST"])
def run_RecordPlotter():
	data = request.get_json()
	recorddata_ids = data.get("recorddata_ids", "")
	filename = data.get("filename", "")

	records_and_activities = DBH.get_recorddata_and_activity_by_record_ids(recorddata_ids)
	records = [[rec_and_act[0]] for rec_and_act in records_and_activities]
	activities = [rec_and_act[1] for rec_and_act in records_and_activities]

	aim_rd = AIM.AppInputManagerRecordData()
	aim_rd.set_activities(activities)
	aim_rd.set_records(records)
	aim_rd.set_key_x(int(data.get("axis_x", "")))
	aim_rd.set_key_y(int(data.get("axis_y", "")))
	aim_rd.set_color_axis(int(data.get("color_key", "")))
	aim_rd.set_filename_prefix(filename)

	if not job_state.start_job(aim_rd, aim_rd.run_plotter):
		abort(409, "A job is already running.")
	return jsonify({
		"current_task": "DataPlotter",
		"current_status": "started",
		"total_progress": 0
	})

@bp_plotter.route("/api/plotting/runPortraitBuilder", methods=["POST"])
def run_PortraitBuilder():
	data = request.get_json()
	filename = data.get("filename", "")
	activities = DBH.get_activities_from_query(data, False)
	activity_ids = [activity.id for activity in activities]
	athlete_ids = data.get("athlete_ids") or None
	if isinstance(athlete_ids, list):
		athlete_ids = [int(athlete_id) for athlete_id in athlete_ids]
	else:
		athlete_ids = None
	# Limit records to the selected date range, athlete(s), and activity type(s)
	# through the already filtered activity ids.
	records = DBH.get_recorddata_for_activities(activity_ids, athlete_ids) if activity_ids else []
	athletes = DBH.get_all_athletes()
	selected_athlete_names = [athlete["name"] for athlete in athletes if athlete_ids is None or athlete["id"] in athlete_ids]
	athlete_name = ", ".join(selected_athlete_names) if selected_athlete_names else "Athlete"
	type_ids = data.get("type_ids") or None
	activity_types = DBH.get_all_activitytypes()
	selected_type_names = [activity_type["name"] for activity_type in activity_types if type_ids is None or activity_type["id"] in [int(type_id) for type_id in type_ids]]
	activity_type_name = ", ".join(selected_type_names) if selected_type_names else "Activity"
	date_min = datetime.fromisoformat(data["date_min"]) if data.get("date_min") else None
	date_max = datetime.fromisoformat(data["date_max"]) if data.get("date_max") else None
	activities_reference = []
	records_reference = []
	if (
		date_min is not None
		and date_max is not None
		and date_min.year == date_max.year
		and (date_min.month, date_min.day) == (1, 1)
		and (date_max.month, date_max.day) == (12, 31)
	):
		activities_reference = DBH.get_activities_by_(
			athlete_ids=athlete_ids,
			activitytype_ids=type_ids,
			date_min=datetime(date_min.year - 1, 1, 1),
			date_max=datetime(date_min.year, 1, 1))
		records_reference = DBH.get_recorddata_for_activities([act.id for act in activities_reference], athlete_ids)
	aim_portrait = AIM.AppInputManagerPortrait()
	aim_portrait.set_references(activities_reference, records_reference)
	aim_portrait.set_activities(activities)
	aim_portrait.set_portrait_data(records, athlete_name, activity_type_name, date_min.date(), date_max.date())
	aim_portrait.set_filename_prefix(filename)

	if not job_state.start_job(aim_portrait, aim_portrait.run_portrait_builder):
		abort(409, "A job is already running.")

	return jsonify({
		"current_task": "DataPortrait",
		"current_status": "started",
		"total_progress": 0
	})

@bp_plotter.route("/api/plotting/progress")
def get_computation_progress():
	job = job_state.current_job
	if job is not None:
		print ("CURRENT JOB: "+str(job.get_current_taskname()))
		progress = job.get_progress_dict()
	else:
		progress = {
			"current_task": "Nothing",
			"current_status": "stopped",
			"total_progress": 0
		}
	return jsonify(progress)

@bp_plotter.route("/api/plotting/getResultPath")
def get_result_path():
	job = job_state.current_job
	if job is not None:
		filepath = job.outputfilepath
	else:
		filepath = "unknown"

	if filepath and filepath != "unknown":
		return jsonify({"result_filename": "/api/plotting/result_image"})
	return jsonify({"result_filename": filepath})

@bp_plotter.route("/api/plotting/result_image")
def get_result_image():
	job = job_state.current_job
	filepath = job.outputfilepath if job is not None else None
	if not filepath or not os.path.isfile(filepath):
		abort(404)
	return send_file(filepath, mimetype="image/png")
