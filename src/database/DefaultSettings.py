#!usr/bin/python
# -*- coding: utf-8 -*-import string

from src.database.DBinit import db
from src.database.Activity import ActivityType
from src.database.Athlete import Athlete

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
