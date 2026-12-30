#!usr/bin/python
# -*- coding: utf-8 -*-import string

from flask import Flask, render_template, send_from_directory, request
from flask_alembic import Alembic

from src.database import DatabaseHandler as DBH
from src.database.DBinit import db

from src.plotting.AxisSpecs import ALL_AXES_DICT

from src.routes import database as database_routes, plotter as plotter_routes, upload as upload_routes
from src.routes.database import bp_database
from src.routes.settings import bp_settings
from src.routes.upload import bp_upload
from src.routes.plotter import bp_plotter

app = Flask(__name__)

# Register blueprints
app.register_blueprint(bp_upload)
app.register_blueprint(bp_database)
app.register_blueprint(bp_settings)
app.register_blueprint(bp_plotter)

# init database:
DB_PATH = "project.db"
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{DB_PATH}"
app.config["ALEMBIC_CONTEXT"] = {"render_as_batch": True}

db.init_app(app)

# Initialize Flask-Alembic and run upgrades
alembic = Alembic(app)
with app.app_context():
	alembic.upgrade()

@app.post("/api/cancel")
def cancel_current_job():
	# Resolve the live job from the same source the dialog polls.
	current_job = {
		"/api/plotting/progress": plotter_routes.current_job,
		"/api/upload/progress": upload_routes.current_job,
		"/api/database/progress/reinitialize_records": database_routes.maintenance_jobs.get("reinitialize_records"),
		"/api/database/progress/regenerate_previews": database_routes.maintenance_jobs.get("regenerate_previews"),
	}.get(request.args.get("progress_url"))
	if current_job is not None:
		current_job.cancel()
	return "", 204

# render html:
@app.route("/")
def index():
	return render_template("index.html")

@app.route("/statistics")
def statistics():
	_athletes = DBH.get_all_athletes()
	_activity_types = DBH.get_all_activitytypes()
	_defaults = DBH.get_default_settings()
	selected_activity_id = request.args.get("activity_id", type=int)
	activities = DBH.get_activities_by_ids([selected_activity_id]) if selected_activity_id is not None else []

	return render_template(
		"statistics.html",
		activities=activities,
		selected_activity_id=selected_activity_id,
		athletes=_athletes,
		activity_years=DBH.get_activity_years(),
		activity_types=_activity_types,
		axisspecs=ALL_AXES_DICT,
		default_setting=_defaults)

@app.route("/maps")
def maps():
	_athletes = DBH.get_all_athletes()
	_activity_types = DBH.get_all_activitytypes()
	_defaults = DBH.get_default_settings()
	selected_activity_id = request.args.get("activity_id", type=int)
	activities = DBH.get_activities_by_ids([selected_activity_id]) if selected_activity_id is not None else []

	return render_template(
		"maps.html",
		activities=activities,
		selected_activity_id=selected_activity_id,
		activity_years=DBH.get_activity_years(),
		athletes=_athletes,
		activity_types=_activity_types,
		default_setting=_defaults)

@app.route("/animations")
def animations():
	_athletes = DBH.get_all_athletes()
	_activity_types = DBH.get_all_activitytypes()
	_defaults = DBH.get_default_settings()
	selected_activity_id = request.args.get("activity_id", type=int)
	activities = DBH.get_activities_by_ids([selected_activity_id]) if selected_activity_id is not None else []

	return render_template(
		"animations.html",
		activities=activities,
		selected_activity_id=selected_activity_id,
		activity_years=DBH.get_activity_years(),
		athletes=_athletes,
		activity_types=_activity_types,
		default_setting=_defaults)

@app.route("/activity")
def activity():
	_athletes = DBH.get_all_athletes()
	_defaults = DBH.get_default_settings()
	return render_template(
		"activity.html",
		activity_ids=DBH.get_all_activity_ids_by_date(),
		athletes=_athletes,
		default_setting=_defaults)

@app.route("/dataportrait")
def dataportrait():
	_athletes = DBH.get_all_athletes()
	_activity_types = DBH.get_all_activitytypes()
	_defaults = DBH.get_default_settings()
	return render_template(
		"dataportrait.html",
		activity_ids=DBH.get_all_activity_ids_by_date(),
		activity_years=DBH.get_activity_years(),
		athletes=_athletes,
		activity_types=_activity_types,
		default_setting=_defaults)

@app.route("/records")
def records():
	_activity_types = DBH.get_all_activitytypes()
	_records = DBH.get_recorddata_by_()
	_defaults = DBH.get_default_settings()

	recordtypes_by_acttype = {}
	records_by_type = {}
	for record in _records:
		if record.activitytype_name not in records_by_type:
			records_by_type[record.activitytype_name] = {}
			recordtypes_by_acttype[record.activitytype_name] = []
		if record.rtype_name not in records_by_type[record.activitytype_name]:
			records_by_type[record.activitytype_name][record.rtype_name] = []
			recordtypes_by_acttype[record.activitytype_name].append(record.rtype_name)
		records_by_type[record.activitytype_name][record.rtype_name].append(record.to_dict())
	for atype in records_by_type:
		records_by_type[atype] = dict(sorted(records_by_type[atype].items(), key=lambda item: item[1][0]["rtype_distance"]))
	return render_template(
		"records.html",
		activity_types=_activity_types,
		recorddata=records_by_type,
		recordtypes=recordtypes_by_acttype,
		axisspecs=ALL_AXES_DICT,
		default_setting=_defaults)

@app.route("/output/<path:filename>")
def return_img_filepath(filename):
	return send_from_directory("output", filename)

# start server
if __name__ == "__main__":
	# run app:
	with app.app_context():
		# print database stats to console
		DBH.get_stats()
		# delete existing records (for testing):
		#db.session.query(DBH.RecordData).delete()
		#db.session.commit()

		# add missing records:
		#print ("... check for missing records ...")
		#all_activities = DBH.get_activities_by_()
		#for activity in all_activities:
		#	...
	app.run(debug=False)
