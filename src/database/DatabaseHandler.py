#!usr/bin/python
# -*- coding: utf-8 -*-import string

import datetime

from sqlalchemy import or_

from src.database.DBinit import db

from src.database.Athlete import Athlete
from src.database.Activity import ActivityType, Activity, ActivityDTO
from src.database.DefaultSettings import DefaultSettings
from src.database.Records import RecordType, RecordData, RecordDataDTO

from src.misc_files import get_metadata_from_file
from src.misc import check_gps_range

### ATHLETES:

def add_athlete(name:str):
	existing_athlete = db.session.execute(db.select(Athlete).filter_by(name=name)).scalar_one_or_none()

	if existing_athlete is None:
		athlete = Athlete(name=name)
		db.session.add(athlete)
		db.session.commit()
	else:
		## todo: raise exception
		print("Error: Athlete with name:",name,"already exists.")
		return

	# if this is the first athlete, make this the default athlete:
	all_athletes = get_all_athletes()
	if len(all_athletes) == 1:
		set_default_settings(athlete_id=all_athletes[0]["id"])

def get_all_athletes():
	athletes = db.session.execute(db.select(Athlete).order_by(Athlete.id)).scalars()
	return [{"id": athlete.id, "name":athlete.name} for athlete in athletes]

def delete_athletes(athlete_ids:list) -> None:
	athletes_to_delete = db.session.execute(db.select(Athlete).where(Athlete.id.in_(athlete_ids))).scalars().all()
	for athlete in athletes_to_delete:
		activity_ids_to_delete = db.session.execute(db.select(Activity.id).where(Activity.athlete_id == athlete.id)).scalars().all()
		delete_activities(activity_ids_to_delete)
		db.session.delete(athlete)
	db.session.commit()

def get_athlete_by_name(name:str) -> Athlete | None:
	return db.session.execute(db.select(Athlete).where(Athlete.name == name)).scalar_one_or_none()


### ACTIVITY TYPES:

def ensure_activitytype_exists(activitytypename:str):
	'''
	Checks if activitytype with specified name exists.
	If not, adds activitytype to the database.

	returns id of activitytype
	'''
	existing_activitytype = ActivityType.query.filter_by(name=activitytypename).first()

	if existing_activitytype is None:
		new_activitytype = ActivityType(name=activitytypename)
		db.session.add(new_activitytype)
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


### ACTIVITIES:

def add_activity_with_metadata(filepath, metadata, athlete_id:int|None=None, athlete_name:str=""):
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

	# check if activity_type is in db & get id:
	activity_type_name = metadata.activitytype_name
	activitytype_id = ensure_activitytype_exists(activity_type_name)

	_datetime = None
	if not metadata.datetime == "unknown":
		_datetime = datetime.datetime.fromisoformat(metadata.datetime)

	# build database entry:
	new_activity = Activity(
		activitytype_id = activitytype_id,
		athlete_id = athlete.id,
		name = metadata.name,
		filepath = filepath,
		datetime = _datetime,
		distance = metadata.distance_total,
		duration = metadata.duration_total,
		elevation = metadata.elevation_gain,
		start_latitude = metadata.start_latitude,
		start_longitude = metadata.start_longitude)
	db.session.add(new_activity)
	db.session.commit()
	return ActivityDTO(new_activity)

def add_activity(filepath, activity_type_name:str|None=None, athlete_id:int|None=None, athlete_name:str=""):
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

def get_activity_years() -> list[int]:
	"""Return sorted years that contain at least one dated activity."""
	datetimes = db.session.execute(
		db.select(Activity.datetime).where(Activity.datetime.is_not(None))
	).scalars().all()
	return sorted({activity_datetime.year for activity_datetime in datetimes}, reverse=True)

def get_activities_by_ids(activity_ids:list):
	activities = db.session.execute(db.select(Activity).where(Activity.id.in_(activity_ids))).scalars().all()
	return [ActivityDTO(activity) for activity in activities]

def get_activities_by_(
		activity_ids:list|None = None,
		athlete_ids:list|None = None,
		activitytype_ids:list|None = None,
		date_min:datetime.datetime|None = None,
		date_max:datetime.datetime|None = None,
		use_unkown_date:bool|None = False):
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

def get_activities_from_query(data, consider_gps):
	# get activity from api request json data
	athlete_ids = data.get("athlete_ids", "")
	type_ids = data.get("type_ids", "")
	date_min = data.get("date_min", "")
	date_max = data.get("date_max", "")
	use_unkown_date = data.get("use_unkown_date", "")
	# Browser date inputs provide YYYY-MM-DD strings. Convert the inclusive
	# selected range to the half-open interval used by get_activities_by_.
	if date_min:
		date_min = datetime.datetime.fromisoformat(date_min)
	if date_max:
		date_max = datetime.datetime.fromisoformat(date_max) + datetime.timedelta(days=1)
	if isinstance(use_unkown_date, str):
		use_unkown_date = use_unkown_date.lower() == "true"

	activities = get_activities_by_(athlete_ids=athlete_ids, activitytype_ids=type_ids, date_min=date_min, date_max=date_max, use_unkown_date=use_unkown_date)

	if consider_gps:
		ref_lat = float(data.get("lat", ""))
		ref_lon = float(data.get("lon", ""))
		ref_range = float(data.get("range", ""))
		relevant_activities = []
		for activity in activities:
			if check_gps_range(activity.start_latitude, activity.start_longitude, ref_lat, ref_lon, ref_range):
				relevant_activities.append(activity)
	else:
		relevant_activities = activities
	return relevant_activities

def delete_activities(activity_ids:list[int]) -> None:
	# find activities:
	activities_to_delete = db.session.execute(db.select(Activity).where(Activity.id.in_(activity_ids))).scalars()
	for activity in activities_to_delete:
		db.session.delete(activity)
	# find corresponding recorddata:
	recorddata_to_delete = db.session.execute(db.select(RecordData).where(RecordData.activity_id.in_(activity_ids))).scalars()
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


### RECORD TYPES:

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

def get_recordtypes_by_(activitytype_id:int|None=None):
	query = db.select(RecordType)

	if activitytype_id is not None:
		query = query.where(RecordType.activitytype_id==activitytype_id)

	recordtypes = db.session.execute(query).scalars().all()
	return recordtypes

def get_recordtypes_by_activitytypename(activitytypename:str|None=None):
	activitytype_id = db.session.execute(db.select(ActivityType.id).where(ActivityType.name == activitytypename)).scalar_one_or_none()
	return get_recordtypes_by_(activitytype_id)

def delete_recordtypes(recordtype_ids:list):
	'''
	Deletes a recordtype and all corresponding recorddata.
	'''
	# find recordtype:
	recordtypes_to_delete = db.session.execute(db.select(RecordType).where(RecordType.id.in_(recordtype_ids))).scalars()
	for recordtype in recordtypes_to_delete:
		db.session.delete(recordtype)
	# find corresponding recorddata:
	recorddata_to_delete = db.session.execute(db.select(RecordData).where(RecordData.recordtype_id.in_(recordtype_ids))).scalars()
	for record in recorddata_to_delete:
		db.session.delete(record)
	db.session.commit()


### RECORD DATA ###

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
		activity_ids:list|None=None,
		recordtype_ids:list|None=None,
		athlete_ids:list|None=None) -> list:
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

def get_recorddata_for_activities(activity_ids:list, athlete_ids:list|None=None) -> list:
	"""Return record DTOs for the selected activities, optionally by athlete."""
	query = db.select(RecordData).where(RecordData.activity_id.in_(activity_ids))
	if athlete_ids is not None:
		query = query.where(RecordData.athlete_id.in_(athlete_ids))
	records = db.session.execute(query).scalars().all()
	return [RecordDataDTO(record) for record in records]


### DEFAULT SETTINGS

def set_default_settings(
		athlete_id:int|None=None,
		activitytype_id:int|None=None,
		mindate:datetime.datetime|None=None,
		latitude:float|None=None,
		longitude:float|None=None) -> None:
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


### DATABASE META / TESTS

def get_stats():
	all_athletes = get_all_athletes()
	all_types = get_all_activitytypes()
	all_activities = db.session.execute(db.select(Activity).order_by(Activity.id)).scalars().all()
	settings = get_default_settings()
	all_recordtypes = db.session.execute(db.select(RecordType)).scalars().all()
	all_records = db.session.execute(db.select(RecordData)).scalars().all()

	print ("All tables:")
	print(db.metadata.tables.keys())

	print ("Database contains:")
	print ("\tnumber of athletes:",len(all_athletes))
	print ("\tnumber of types:",len(all_types))
	print ("\tnumber of activities:",len(all_activities))
	if all_recordtypes is not None:
		print ("\tnumber of record types:", len(all_recordtypes))
	if all_records is not None:
		print ("\tnumber of records:", len(all_records))
	if settings is not None:
		print ("\tsettings:",settings)
	else:
		print ("\tsettings: None")

def test_db():
	print ("\n #### run test_db ####\n")
	#add_activitytype("Biking")
	#add_activitytype("Hiking")
	#add_athlete("Ango")
	#add_athlete("Tester")

	debug_print_all()

def debug_print_all():

	print ("Activity types:")
	all_activities = get_all_activitytypes()
	for act in all_activities:
		print (act["id"],":",act["name"])

	print ("Athletes:")
	athletes = get_all_athletes()
	for ath in athletes:
		print (ath["id"],":",ath["name"])

	print ("Activities:")
	activities = db.session.execute(db.select(Activity).order_by(Activity.id)).scalars()
	print (["id: "+str(act.id)+", path: "+str(act.filepath) for act in activities])

	print ("Record types:")
	types = db.session.execute(db.select(RecordType)).scalars().all()
	print ([type.name+" ("+str(type.distance)+") ("+str(type.activitytype_id)+")" for type in types])
