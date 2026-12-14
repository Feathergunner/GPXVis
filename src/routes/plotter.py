#!usr/bin/python
# -*- coding: utf-8 -*-import string

import threading

from flask import Blueprint, request, jsonify

from src import AppInputManager as AIM
from src.database import DatabaseHandler as DBH

global current_job
current_job = None

aim_rmap = AIM.AppInputManagerRouteMap()
aim_ta = AIM.AppInputManagerTourAnimation()
aim_ad = AIM.AppInputManagerActivityData()
aim_rd = AIM.AppInputManagerRecordData()
aim_bp = AIM.AppInputManagerBarPlot()

bp_plotter = Blueprint("plotting", __name__)

@bp_plotter.route("/api/plotting/runTourAnimation", methods=["POST"])
def runTourAnimation():
	global current_job
	data = request.get_json()
	activity_ids = data.get("activity_ids", "")

	aim_ta.set_activities(DBH.get_activities_by_ids(activity_ids))
	aim_ta.set_zoom(data.get("mapzoom", ""))
	#aim_ta.set_color_axis(int(data.get("color_key", "")))
	aim_ta.set_animation_settings(int(data.get("animation_speedup", "")), int(data.get("animation_fps", "")), bool(data.get("animation_zoom_in", "")))
	aim_ta.set_filename_prefix(data.get("filename", ""))
	
	current_job = aim_ta
	current_job.start_progress()
	thread = threading.Thread(target=aim_ta.run_animation_builder)
	thread.start()
	return jsonify({
		"current_task": "TourAnimation",
		"current_status": "started",
		"total_progress": 0
	})

@bp_plotter.route("/api/plotting/runMapPlotter", methods=["POST"])
def run_MapPlotter():
	global current_job
	data = request.get_json()

	activity_ids = data.get("activity_ids", "")
	mapzoom = data.get("mapzoom", "")
	filename = data.get("filename", "")

	aim_rmap.set_activities(DBH.get_activities_by_ids(activity_ids))
	aim_rmap.set_zoom(int(mapzoom))
	aim_rmap.set_filename_prefix(filename)
	
	current_job = aim_rmap
	current_job.start_progress()
	thread = threading.Thread(target=aim_rmap.run_plotter)
	thread.start()
	return jsonify({
		"current_task": "MapPlotter",
		"current_status": "started",
		"total_progress": 0
	})

@bp_plotter.route("/api/plotting/runDataPlotter", methods=["POST"])
def run_DataPlotter():
	global current_job
	data = request.get_json()
	activity_ids = data.get("activity_ids", "")
	filename = data.get("filename", "")

	aim_ad.set_activities(DBH.get_activities_by_ids(activity_ids))
	aim_ad.set_key_x(int(data.get("axis_x", "")))
	aim_ad.set_key_y(int(data.get("axis_y", "")))
	aim_ad.set_color_axis(int(data.get("color_key", "")))
	aim_ad.set_filename_prefix(filename)

	current_job = aim_ad
	current_job.start_progress()
	thread = threading.Thread(target=aim_ad.run_plotter)
	thread.start()
	return jsonify({
		"current_task": "DataPlotter",
		"current_status": "started",
		"total_progress": 0
	})

@bp_plotter.route("/api/plotting/runBarPlotter", methods=["POST"])
def run_BarPlotter():
	global current_job
	data = request.get_json()
	activity_ids = data.get("activity_ids", "")
	filename = data.get("filename", "")

	aim_bp.set_activities(DBH.get_activities_by_ids(activity_ids))
	aim_bp.set_filename_prefix(filename)

	current_job = aim_bp
	current_job.start_progress()
	thread = threading.Thread(target=aim_bp.run_plotter)
	thread.start()
	return jsonify({
		"current_task": "BarPlotter",
		"current_status": "started",
		"total_progress": 0
	})

@bp_plotter.route("/api/plotting/runRecordPlotter", methods=["POST"])
def run_RecordPlotter():
	global current_job
	data = request.get_json()
	recorddata_ids = data.get("recorddata_ids", "")
	filename = data.get("filename", "")

	records_and_activities = DBH.get_recorddata_and_activity_by_record_ids(recorddata_ids)
	records = [[rec_and_act[0]] for rec_and_act in records_and_activities]
	activities = [rec_and_act[1] for rec_and_act in records_and_activities]

	aim_rd.set_activities(activities)
	aim_rd.set_records(records)
	aim_rd.set_key_x(int(data.get("axis_x", "")))
	aim_rd.set_key_y(int(data.get("axis_y", "")))
	aim_rd.set_color_axis(int(data.get("color_key", "")))
	aim_rd.set_filename_prefix(filename)

	current_job = aim_rd
	current_job.start_progress()
	thread = threading.Thread(target=aim_rd.run_plotter)
	thread.start()
	return jsonify({
		"current_task": "DataPlotter",
		"current_status": "started",
		"total_progress": 0
	})

@bp_plotter.route("/api/plotting/runPortraitBuilder", methods=["POST"])
def run_PortraitBuilder():
	global current_job
	data = request.get_json()
	filename = data.get("filename", "")
	activities = DBH.get_activities_from_query(data, False)


	## todo: create multiple cool plots from activities, combine to a sharepic


	return jsonify({
		"current_task": "ReviewBuilder",
		"current_status": "started",
		"total_progress": 0
	})

@bp_plotter.route("/api/plotting/progress")
def get_computation_progress():
	global current_job
	if current_job is not None:
		print ("CURRENT JOB: "+str(current_job.get_current_taskname()))
		progress = current_job.get_progress_dict()
	else:
		progress = {
			"current_task": "Nothing",
			"current_status": "stopped",
			"total_progress": 0
		}
	return jsonify(progress)

@bp_plotter.route("/api/plotting/getResultPath")
def get_result_path():
	global current_job
	if current_job is not None:
		filepath = current_job.outputfilepath
	else:
		filepath = "unknown"

	return jsonify({
		"result_filename": filepath
		})
