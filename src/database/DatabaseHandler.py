#!usr/bin/python
# -*- coding: utf-8 -*-import string

from flask_sqlalchemy import SQLAlchemy

from src.database.DBinit import db

from src.database.Athlete import Athlete, get_all_athletes
from src.database.Activity import ActivityType, Activity, ActivityDTO, get_all_activitytypes
from src.database.DefaultSettings import DefaultSettings, get_default_settings
from src.database.Records import RecordType, RecordData, RecordDataDTO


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