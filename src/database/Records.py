#!usr/bin/python
# -*- coding: utf-8 -*-import string

from src.database.DBinit import db
from src.database.Athlete import Athlete
from src.database.Activity import ActivityType, Activity, ActivityDTO

from src.misc import format_time_hours

class RecordType(db.Model):
	'''
	A record type specifies a record category, that is an activity and a distance
	'''
	id = db.Column(db.Integer, primary_key=True)
	activitytype_id = db.Column(db.Integer, db.ForeignKey(ActivityType.id),nullable=False)
	distance = db.Column(db.Float, nullable=False)
	name = db.Column(db.String, nullable=False)

def add_recordtype(
		activitytype_id:int,
		distance:float,
		name:str):
	# check if recordtype exist:
	existing_records = db.session.execute(db.select(RecordType).where(RecordType.name==name, RecordType.activitytype_id==activitytype_id)).scalar_one_or_none()
	if existing_records is None:
		new_recordtype = RecordType(
			activitytype_id=activitytype_id,
			distance=distance,
			name=name)
		db.session.add(new_recordtype)
		db.session.commit()
	else:
		# recordtype already exists!
		return

def get_recordtypes_by_(activitytype_id:int=None):
	query = db.select(RecordType)

	if activitytype_id is not None:
		query = query.where(RecordType.activitytype_id==activitytype_id)

	recordtypes = db.session.execute(query).scalars().all()
	return recordtypes

def get_recordtypes_by_activitytypename(activitytypename:str=None):
	activitytype_id = db.session.execute(db.select(ActivityType.id).where(ActivityType.name == activitytypename)).scalar_one_or_none()
	return get_recordtypes_by_(activitytype_id)

### RECORD DATA ###

class RecordData(db.Model):
	'''
	A record data object holds a specific instance of an record,
	that is a specific time that an athlete achieved in a specific activity
	'''
	id = db.Column(db.Integer, primary_key=True)
	recordtype_id = db.Column(db.Integer, db.ForeignKey(RecordType.id))
	athlete_id = db.Column(db.Integer, db.ForeignKey(Athlete.id))
	activity_id = db.Column(db.Integer, db.ForeignKey(Activity.id))
	# the time the athlete took for the required distance:
	time = db.Column(db.Float, nullable=False)
	# the elevation gain during the record distance:
	elevation_gain = db.Column(db.Float)
	# the elevation delta during the record distance:
	elevation_delta = db.Column(db.Float)
	# the timepoint during the activity where the record starts:
	starttime = db.Column(db.Float, nullable=False)
	# the timepoint during the activity where the record ends:
	endtime = db.Column(db.Float)


class RecordDataDTO():
	def __init__(self, recorddata:RecordData):
		# original data:
		self.activity_type_id = db.session.execute(db.select(RecordType.activitytype_id).where(RecordType.id==recorddata.recordtype_id)).scalar_one_or_none()
		self.id = recorddata.id
		self.recordtype_id = recorddata.recordtype_id
		self.athlete_id = recorddata.athlete_id
		self.activity_id = recorddata.activity_id
		self.time = recorddata.time
		self.elevation_gain = recorddata.elevation_gain
		self.elevation_delta = recorddata.elevation_delta
		self.starttime = recorddata.starttime
		self.datetime = db.session.execute(db.select(Activity.datetime).where(Activity.id == recorddata.activity_id)).scalar_one_or_none()
		# pre-formatted data:
		self.activitytype_name = db.session.execute(db.select(ActivityType.name).where(ActivityType.id==self.activity_type_id)).scalar_one_or_none()
		self.time_hms = format_time_hours(recorddata.time, include_seconds=True)
		self.rtype_name = db.session.execute(db.select(RecordType.name).where(RecordType.id == recorddata.recordtype_id)).scalar_one_or_none()
		self.rtype_distance = db.session.execute(db.select(RecordType.distance).where(RecordType.id == recorddata.recordtype_id)).scalar_one_or_none()
		self.athlete_name = db.session.execute(db.select(Athlete.name).where(Athlete.id == recorddata.athlete_id)).scalar_one_or_none()
		self.activity_name = db.session.execute(db.select(Activity.name).where(Activity.id == recorddata.activity_id)).scalar_one_or_none()

		if recorddata.endtime is not None:
			self.endtime = recorddata.endtime
		else:
			self.endtime = recorddata.starttime+recorddata.time
		if self.datetime is not None:
			self.date = f"{self.datetime.day:02d}.{self.datetime.month:02d}.{self.datetime.year:d}"
		else:
			self.date = "01.01.1900"

	def to_dict(self) -> dict:
		return {
			"activity_type_id" : self.activity_type_id,
			"id" : self.id,
			"recordtype_id" : self.recordtype_id,
			"athlete_id" : self.athlete_id,
			"activity_id" : self.activity_id,
			"time" : self.time,
			"elevation_gain" : self.elevation_gain,
			"elevation_delta" : self.elevation_delta,
			"starttime" : self.starttime,
			"endtime" : self.endtime,
			"datetime" :  self.datetime,
			"activitytype_name" : self.activitytype_name,
			"time_hms" : self.time_hms,
			"rtype_name" : self.rtype_name,
			"rtype_distance" : self.rtype_distance,
			"athlete_name" : self.athlete_name,
			"activity_name" : self.activity_name,
			"date" : self.date
		}

def add_recorddata(
		recordtype_id:int,
		activity_id:int,
		time:float,
		starttime:float,
		elevation_gain:float,
		elevation_delta:float):
	# check if this record (i.e. combination of activity and recordtype) already exists:
	existing_record = db.session.execute(db.select(RecordData).where(RecordData.activity_id==activity_id, RecordData.recordtype_id==recordtype_id)).scalar_one_or_none()
	if existing_record is None:
		new_recorddata = RecordData(
			recordtype_id=recordtype_id,
			athlete_id=db.session.execute(db.select(Activity.athlete_id).where(Activity.id==activity_id)).scalar_one_or_none(),
			activity_id=activity_id,
			time=time,
			starttime=starttime,
			endtime=starttime+time,
			elevation_gain=elevation_gain,
			elevation_delta=elevation_delta)
		db.session.add(new_recorddata)
		db.session.commit()
		return RecordDataDTO(new_recorddata)
	else:
		# record already exists!
		return None

def get_recorddata_and_activity_by_record_ids(recorddata_ids:list):
	records_and_activities = db.session.execute(
		db.select(RecordData, Activity)
			.join(Activity, Activity.id == RecordData.activity_id)
			.where(RecordData.id.in_(recorddata_ids))).all()
	return [[RecordDataDTO(rec_act[0]), ActivityDTO(rec_act[1])] for rec_act in records_and_activities]

def get_recorddata_by_(
		activity_ids:list=None,
		recordtype_ids:list=None,
		athlete_ids:list=None) -> list:
	'''
	Get from database:
	- all records of a single athlete
	- all records of a specific type
	- the unique record of a specific type of an athlete
	- all records.
	'''
	query = db.select(RecordData)

	# restrict by activity:
	if activity_ids is not None:
		query = query.where(
			RecordData.activity_id.in_(activity_ids))

	# restrict by recordtype:
	if recordtype_ids is not None:
		query = query.where(
			RecordData.recordtype_id.in_(recordtype_ids))

	# restrict by acthlte:
	if athlete_ids is not None:
		query = query.where(
			RecordData.athlete_id.in_(athlete_ids))

	records = db.session.execute(query).scalars().all()
	return [RecordDataDTO(record) for record in records]