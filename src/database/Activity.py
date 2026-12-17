#!usr/bin/python
# -*- coding: utf-8 -*-import string

from src.database.DBinit import db
from src.database.Athlete import Athlete

from src.misc import construct_pace_string, construct_speed_string, format_time_hours

class ActivityType(db.Model):
	id = db.Column(db.Integer, primary_key=True)
	name = db.Column(db.String, nullable=False, unique=True)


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
		self.distance_km = round(activity.distance/1000,3)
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
			self.duration_hms = format_time_hours(activity.duration, include_seconds=True)
			self.speed = construct_speed_string(activity.duration, activity.distance)
			self.pace = construct_pace_string(activity.duration, activity.distance)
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
