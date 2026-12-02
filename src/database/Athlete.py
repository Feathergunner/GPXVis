#!usr/bin/python
# -*- coding: utf-8 -*-import string

from src.database.DBinit import db

class Athlete(db.Model):
	id = db.Column(db.Integer, primary_key=True)
	name = db.Column(db.String, nullable=False, unique=True)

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

def get_athlete_by_name(name:str) -> Athlete:
	return db.session.execute(db.select(Athlete).where(Athlete.name == name)).scalar_one_or_none()
