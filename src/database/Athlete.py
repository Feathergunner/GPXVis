#!usr/bin/python
# -*- coding: utf-8 -*-import string

from src.database.DBinit import db

class Athlete(db.Model):
	id = db.Column(db.Integer, primary_key=True)
	name = db.Column(db.String, nullable=False, unique=True)
