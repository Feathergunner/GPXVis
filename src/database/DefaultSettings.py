#!usr/bin/python
# -*- coding: utf-8 -*-import string

import datetime

from src.database.DBinit import db
from src.database.Athlete import Athlete
from src.database.Activity import ActivityType

class DefaultSettings(db.Model):
	'''
	Default settings are user-defined:
	an athlete, an activity, a location, and a earliest date.
	These are used as default values in the corresponding UI elements.
	'''
	id = db.Column(db.Integer, primary_key=True)
	athlete_id = db.Column(db.Integer, db.ForeignKey(Athlete.id),nullable=True)
	activitytype_id = db.Column(db.Integer, db.ForeignKey(ActivityType.id),nullable=True)
	mindate = db.Column(db.DateTime, nullable=True)
	location_latitude = db.Column(db.Float, nullable=True)
	location_longitude = db.Column(db.Float, nullable=True)

	@property
	def to_dict(self):
		key_value_pairs = {
				"athlete_id" : self.athlete_id,
				"activitytype_id" : self.activitytype_id,
				"mindate" : self.mindate,
				"location_latitude" : self.location_latitude,
				"location_longitude" : self.location_longitude
		}
		settings_dict = {
			key : key_value_pairs[key] for key in key_value_pairs if key_value_pairs[key] is not None
		}
		return settings_dict

def set_default_settings(
		athlete_id:int=None,
		activitytype_id:int=None,
		mindate:datetime.datetime=None,
		latitude:float=None,
		longitude:float=None) -> None:
	# get default setting, if one exists:
	setting = db.session.execute(db.select(DefaultSettings).order_by(DefaultSettings.id)).scalar_one_or_none()
	if setting is None:
		# create new setting
		setting = DefaultSettings()
		db.session.add(setting)
		db.session.commit()
	# (else overwrite existing setting)

	if athlete_id is not None:
		setting.athlete_id = athlete_id
	if activitytype_id is not None:
		setting.activitytype_id = activitytype_id
	if mindate is not None:
		setting.mindate = mindate
	if latitude is not None and longitude is not None:
		setting.location_latitude = latitude
		setting.location_longitude = longitude

	db.session.commit()

def get_default_settings():
	'''
	Gets default settings from database.
	Assumes there is only one default setting.
	'''
	settings = db.session.execute(db.select(DefaultSettings).order_by(DefaultSettings.id)).scalar_one_or_none()
	if settings is None:
		return None
	return settings.to_dict
