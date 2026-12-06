#!usr/bin/python
# -*- coding: utf-8 -*-import string

from flask import Blueprint, render_template, request, jsonify

from src.database import DatabaseHandler as DBH

bp_settings = Blueprint("settings", __name__)

@bp_settings.route("/settings")
def settings():
	_athletes = DBH.get_all_athletes()
	_activity_types = DBH.get_all_activitytypes()
	_defaults = DBH.get_default_settings()

	return render_template(
		"settings.html",
		athletes=_athletes,
		activity_types=_activity_types,
		default_setting=_defaults)

@bp_settings.route("/api/settings/update_settings", methods=["POST"])
def update_settings():
	data = request.get_json()
	athlete_ids = data.get("athlete_ids", "")
	type_ids = data.get("type_ids", "")
	ref_lat_raw = data.get("lat", "")
	ref_lon_raw = data.get("lon", "")
	if ref_lat_raw < 0:
		ref_lat = None
	else:
		ref_lat = float(ref_lat_raw)
	if ref_lon_raw < 0:
		ref_lon = None		
	else:
		ref_lon = float(ref_lon_raw)

	if len(athlete_ids) == 0:
		athlete_id = None
	else:
		athlete_id = athlete_ids[0]
	if len(type_ids) == 0:
		type_id = None
	else:
		type_id = type_ids[0]
	min_date = None
	DBH.set_default_settings(athlete_id, type_id, min_date, ref_lat, ref_lon)
	return {"status": "ok"}

@bp_settings.route("/api/settings/get_default_map_parameter")
def get_default_map_parameter():
	defaults = DBH.get_default_settings()
	if defaults is not None:
		return jsonify({
			"default_latitude": defaults["location_latitude"],
			"default_longitude": defaults["location_longitude"]})
	else:
		return jsonify({
			"default_latitude": 0,
			"default_longitude": 0})