#!usr/bin/python
# -*- coding: utf-8 -*-import string

import datetime

from src.database.DBinit import db
from src.database.Athlete import Athlete

from src.misc import construct_pace_string, construct_speed_string, format_time_hours

class ActivityType(db.Model):
	id = db.Column(db.Integer, primary_key=True)
	name = db.Column(db.String, nullable=False, unique=True)

def ensure_activitytype_exists(activitytypename:str):
	'''
	Checks if activitytype with specified name exists.
	If not, adds activitytype to the database.

	returns id of activitytype
	'''
	existing_activitytype = ActivityType.query.filter_by(name=activitytypename).first()
	#existing_activitytype_id = db.session.execute(db.select(ActivityType.id).where(ActivityType.name == name)).scalar_one_or_none()

	if existing_activitytype is None:
		new_activitytype = ActivityType(name=name)
		db.session.add(activity)
		db.session.commit()
		return new_activitytype.id
	else:
		return existing_activitytype.id

def get_all_activitytypes():
	types = db.session.execute(db.select(ActivityType).order_by(ActivityType.id)).scalars()
	return [{"id": type.id, "name":type.name} for type in types]

def delete_types(activitytype_ids:list) -> None:
	types_to_delete = db.session.execute(db.select(ActivityType).where(ActivityType.id.in_(activitytype_ids))).scalars().all()
	for type in types_to_delete:
		activity_ids_to_delete = db.session.execute(db.select(Activity.id).where(Activity.activitytype_id == type.id)).scalars().all()
		delete_activities(activity_ids_to_delete)
		db.session.delete(type)
	db.session.commit()


class Activity(db.Model):
	id = db.Column(db.Integer, primary_key=True)
	activitytype_id = db.Column(db.Integer, db.ForeignKey(ActivityType.id),nullable=False)
	athlete_id = db.Column(db.Integer, db.ForeignKey(Athlete.id),nullable=False)
	name = db.Column(db.String)
	filepath = db.Column(db.String,nullable=False)
	datetime = db.Column(db.DateTime, nullable=True)
	distance = db.Column(db.Float)
	duration = db.Column(db.Float)
	elevation = db.Column(db.Float)
	start_gpx_index = db.Column(db.Integer, default=0)
	start_latitude = db.Column(db.Float)
	start_longitude = db.Column(db.Float)
	imagepath_preview = db.Column(db.String, nullable=True)


class ActivityDTO():
	def __init__(self, activity:Activity):
		# original data:
		self.id = activity.id
		self.activitytype_id = activity.activitytype_id
		self.athlete_id = activity.athlete_id
		self.name = activity.name
		self.filepath = activity.filepath
		self.datetime = activity.datetime
		self.distance = round(activity.distance)
		self.duration = activity.duration
		self.elevation = round(activity.elevation) # total elevation gain
		self.minimum_elevation = -1 # lowest point during activity
		self.maximum_elevation = -1 # highest point during activity
		self.start_latitude = activity.start_latitude
		self.start_longitude = activity.start_longitude
		if activity.start_gpx_index is None:
			self.start_gpx_index = 0
		else:
			self.start_gpx_index = activity.start_gpx_index
		# additional, pre-formatted data:
		self.type_name = db.session.execute(db.select(ActivityType.name).filter_by(id=activity.activitytype_id)).scalar_one_or_none()
		self.athlete_name = db.session.execute(db.select(Athlete.name).filter_by(id=activity.athlete_id)).scalar_one_or_none()
		self.distance_km = round(self.distance/1000,1)
		self.startpos_str = f"({self.start_latitude:.3f},{self.start_longitude:.3f})"
		if activity.datetime is not None:
			date = activity.datetime.date()
			self.date = f"{date.day:02d}.{date.month:02d}.{date.year:d}"
			time = activity.datetime.time()
			self.time = f"{time.hour:02d}:{time.minute:02d}"
		else:
			self.date = "unknown"
			self.time = "unknown"
		if activity.duration > 0:
			self.duration_hms = format_time_hours(self.duration, include_seconds=True)
			self.speed = construct_speed_string(self.duration, self.distance)
			self.pace = construct_pace_string(self.duration, self.distance)
		else:
			self.duration_hms = "--"
			self.speed = "--" # avg. speed in km/h
			self.pace = "--" # avg. pace in min/km
		self.imagepath_preview = activity.imagepath_preview

	def to_dict(self) -> dict:
		return {
			"id" : self.id,
			"activitytype_id" : self.activitytype_id,
			"athlete_id" : self.athlete_id,
			"name" : self.name,
			"filepath" : self.filepath,
			"datetime" : self.datetime,
			"distance" : self.distance,
			"duration" : self.duration,
			"elevation" : self.elevation, 
			"minimum_elevation" : self.minimum_elevation,
			"maximum_elevation" : self.maximum_elevation,
			"start_latitude" : self.start_latitude,
			"start_longitude" : self.start_longitude,
			"start_gpx_index" : self.start_gpx_index,
			"type_name" : self.type_name,
			"athlete_name" : self.athlete_name,
			"distance_km" : self.distance_km,
			"duration_hms" : self.duration_hms,
			"speed" : self.speed,
			"pace" : self.pace,
			"date" : self.date,
			"time" : self.time,
			"startpos_str" : self.startpos_str,
			"imagepath_preview" : self.imagepath_preview
		}


def add_activity(filepath, activity_type_name:str=None, athlete_id:int=None, athlete_name:str=""):
	# check if athlete is in db & get id:
	athlete = None
	if athlete_id is not None:
		athlete = Athlete.query.filter_by(id=athlete_id).first()
	else:
		athlete = Athlete.query.filter_by(name=athlete_name).first()
	if athlete is None:
		athlete = Athlete(name=athlete_name)
		db.session.add(athlete)
		db.session.flush()

	# get metadata from parsed file:
	with open(filepath, 'r') as activityfile:
		metadata = get_metadata_from_file(activityfile, True)

	# check if activity_type is in db & get id:
	if activity_type_name is None:
		activity_type_name = metadata["type"]
	activitytype_id = ensure_activitytype_exists(activity_type_name)

	_datetime = None
	if not metadata["datetime"] == "unknown":
		_datetime = datetime.datetime.fromisoformat(metadata["datetime"])

	# build database entry:
	new_activity = Activity(
		activitytype_id = activitytype_id,
		athlete_id = athlete.id,
		name = metadata["name"],
		filepath = filepath,
		datetime = _datetime,
		distance = metadata["total distance"],
		duration = metadata["total duration"].total_seconds(),
		elevation = metadata["total elevation"],
		start_latitude = metadata["lat"],
		start_longitude = metadata["lon"])
	db.session.add(new_activity)
	db.session.commit()
	return ActivityDTO(new_activity)

def get_all_activity_ids_by_date():
	activities = db.session.execute(db.select(Activity.id).order_by(Activity.datetime)).scalars().all()
	return [activity for activity in activities]

def get_activities_by_ids(activity_ids:list):
	activities = db.session.execute(db.select(Activity).where(Activity.id.in_(activity_ids))).scalars().all()
	return [ActivityDTO(activity) for activity in activities]

def get_activities_by_(
		activity_ids:list = None,
		athlete_ids:list = None,
		activitytype_ids:list = None,
		date_min:datetime.datetime = None,
		date_max:datetime.datetime = None,
		use_unkown_date:bool = False):
	'''
	Gets specified activities from database.
	if athlete_ids is None, all athletes are considered
	if activitytype_ids is None, all activity_types are considered
	'''

	query = db.select(Activity)

	# restrict by activity_id:
	if activity_ids is not None:
		query = query.where(
			Activity.id.in_(activity_ids))

	# restrict by acthlte:
	if athlete_ids is not None:
		query = query.where(
			Activity.athlete_id.in_(athlete_ids))

	# restrict by activitytype:
	if activitytype_ids is not None:
		query = query.where(
			Activity.activitytype_id.in_(activitytype_ids))

	# restrict by date:
	if date_min is not None and date_max is not None:
		if use_unkown_date:
			query = query.where(or_(
				Activity.datetime.is_(None),
				Activity.datetime >= date_min, Activity.datetime < date_max))
		else:
			query = query.where(
				Activity.datetime >= date_min, Activity.datetime < date_max)
	activities = db.session.execute(query.order_by(Activity.datetime)).scalars().all()
	return [ActivityDTO(activity) for activity in activities]

def delete_activities(activity_ids:list) -> None:
	# find activities:
	activities_to_delete = db.session.execute(db.select(Activity).where(Activity.id.in_(activity_ids)))
	for activity in activities_to_delete:
		db.session.delete(activity)
	# find corresponding recorddata:
	recorddata_to_delete = db.session.execute(db.select(RecordData).where(RecordData.activity_id.in_(activity_ids)))
	for record in recorddata_to_delete:
		db.session.delete(record)
	db.session.commit()

def rename_activities(activity_ids:list, new_name:str) -> None:
	'''
	Reset Activity.name
	'''
	activities = db.session.execute(db.select(Activity).where(Activity.id.in_(activity_ids))).scalars().all()
	if activities is None:
		# todo: raise exception
		return
	counter = 0
	suffix = ""
	if len(activities) > 1:
		counter = 1
		suffix = "_"+str(counter)
	for activity in activities:
		activity.name = new_name+suffix
		counter += 1
		suffix = "_"+str(counter)
	db.session.commit()