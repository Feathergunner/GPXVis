#!usr/bin/python
# -*- coding: utf-8 -*-import string

import os
import json
from datetime import timedelta, datetime, date
import math
import re
import gpxpy
from numpy.core import numeric

from src.misc_geometry import get_latlon_vector_length

MAP_DIM_TILE = 256
MAP_DEFAULT_ZOOM = 14

date_format = r"\d\d\d\d-\d\d-\d\d"
date_regex = re.compile(date_format)

def get_sanitized_value(value) -> float:
	'''
	convert datetime or timedelta values to numeric
	'''
	if isinstance(value, timedelta):
		return value.total_seconds()
	elif isinstance(value, datetime) or isinstance(value, date):
		return value.toordinal()
	else:
		return value

def check_datestr_format(datestr:str) -> bool:
	# check if dates are in isoformat (we don't care if dates are actually correct)
	if datestr is not None and date_regex.match(datestr) is None:
		return False
	return True

def load_json(filepath:str):
	with open(filepath, "r", encoding="utf-8") as f:
		return json.load(f)

def save_json(data, filepath:str) -> None:
	with open(filepath, "w", encoding="utf-8") as f:
		json.dump(data, f, indent=2)
		
def display_json(title:str, jsondata) -> None:
    """Format API output for better readability."""
    dashed = "-"*20
    header = f"{dashed} {title} {dashed}"
    footer = "-"*len(header)
    print(header)
    print(json.dumps(jsondata, indent=4))
    print(footer)
	
def ensure_dir_exists(directory:str) -> None:
	if not os.path.exists(directory):
		os.makedirs(directory)

def ensure_unique_filename(folder, filename, filetype="png") -> str:
	ensure_dir_exists(folder)
	counter = 0
	suffix = ""
	while os.path.isfile(os.path.join(folder, filename+suffix+"."+filetype)):
		counter += 1
		suffix = "_"+str(counter)
	return filename+suffix

# Helper function to transform pace time from "m:ss"-format to float
def pace_to_float(pace_str:str) -> float | None:
    try:
        minutes, seconds = map(int, pace_str.strip().split(':'))
        return minutes + seconds / 60
    except Exception as e:
        print(f"Fehler beim Parsen von Pace '{pace_str}': {e}")
        return None

# Helper function to compute average pace in min/km
# from total duration in seconds and total distance in m
# returns a formatted string
def construct_pace_string(time:int, distance:int) -> str:
	# pace in minutes per km:
	pace = (time/60) / (distance/1000)
	return float_to_pace_str(pace)

# Helper function to transform time in minutes from float to "m:ss"-String
# returns a formatted string
def float_to_pace_str(pace_float:float) -> str:
    total_seconds = int(round(pace_float * 60))
    minutes = total_seconds // 60
    seconds = total_seconds % 60
    return f"{minutes}:{seconds:02d}"

# Helper function to compute average speed in km/h
# returns a formatted string with one decimal point
def construct_speed_string(time:int, distance:int) -> str:
	# speed in km/h:
	speed = (distance/1000) / (time/3600)
	return f"{speed:.1f}"
	
def format_time(seconds:int) -> str | None:
	'''
	formats an int of time in seconds into a string of min:sec
	'''
	if seconds < 0 or seconds is None:
		return None
	minutes = int(seconds // 60)
	secs = int(seconds % 60)
	return f"{minutes}:{secs:02}"

def format_time_hours(seconds:int, include_seconds:bool=False) -> str | None:
	'''
	formats an int of time in seconds into a string of min:sec
	'''
	if seconds < 0 or seconds is None:
		return None
	hours = int(seconds//3600)
	minutes = int((seconds%3600) // 60)
	secs = int(seconds % 60)
	if include_seconds:
		return f"{hours}:{minutes:02}:{secs:02}"
	else:
		return f"{hours}:{minutes:02}"

def parse_full_date(date_str:str) -> date | None:
	# date_str: in format YYYY-MM-DDT....
	try:
		date_part = date_str.split('T')[0] if date_str else None
		date_as_date = datetime.strptime(date_part, '%Y-%m-%d').date() if date_part else None
		return date_as_date 
	except Exception as e:
		print(f"Error while parsing date '{date_str}': {e}")
		return None
		
def parse_isodatestring(date_str:str) -> date:
	'''
	Parses a string in format YYYY-MM-DD to the corresponding datetime.date-object
	'''
	if date_str is None:
		return None
	datesplit = date_str.split('-')
	return date(int(datesplit[0]), int(datesplit[1]), int(datesplit[2]))

def get_timestamp_in_seconds(date_str:str) -> int | None:
	# date_str: in format YYYY-MM-DDTHH:MM:SSZ
	try:
		utc_dt = datetime.strptime(date_str, '%Y-%m-%dT%H:%M:%S.%fZ')
		# Convert UTC datetime to seconds since the Epoch
		timestamp = (utc_dt - datetime(1970, 1, 1)).total_seconds()
		return int(timestamp)
	except Exception as e:
		print(f"Error while parsing date '{date_str}': {e}")
		return None

def latlong_to_merccoords(lat:float, lon:float, zoom:int=MAP_DEFAULT_ZOOM) -> tuple:
	'''
	computes the (x,y)-coordinates from (latitude, longitude) data, to fetch map tiles from mercerator projected online map service

	maths from https://wiki.openstreetmap.org/wiki/Slippy_map_tilenames#Derivation_of_tile_names
	'''
	x = int((lon+180)/360 * 2**zoom)
	y = int((1-(math.log(math.tan(lat*(math.pi/180))+(1/(math.cos(lat*(math.pi/180))))))/math.pi)*2**(zoom-1))
	return (x,y)

def tile_xy_to_latlon(x:int, y:int, zoom:int=MAP_DEFAULT_ZOOM) -> tuple:
	lon = (x/(2**zoom))*360-180
	lat = math.atan(math.sinh(math.pi-(y/2**zoom)*2*math.pi))*(180/math.pi)
	return (lat, lon)

def check_daterange(datestring:date, min_date:date, max_date:date) -> bool:
	'''
	datestring: specifies a date in the format DD.MM.YYYY
	Checks if the date specified by datestring is within [min_date, max_date]
	If one of min_date, max_date is None, interval is considered to be open (in that direction)
	'''
	if min_date is not None and min_date > datestring:
		# datestring before min_date
		return False
	if max_date is not None and max_date < datestring:
		# datestring after max_date
		return False
	return True

def check_gps_range(lat:float, lon:float, ref_lat:float, ref_lon:float, delta_km:float) -> bool:
	'''
	checks if coordinate (lat, lon) is within delta-range (in km) of reference point (ref_lat, ref_lon)
	'''
	if ref_lat is None or ref_lon is None or delta_km is None:
		return True

	dist_m = get_latlon_vector_length(lat-ref_lat, lon-ref_lon)
	#print ("distance in m between (",lat, lon,") and (",ref_lat, ref_lon,") is: ",dist_m)
	dist_km = dist_m/1000
	#print ("distance in km between (",lat, lon,") and (",ref_lat, ref_lon,") is: ",dist_km)
	if dist_km < delta_km:
		return True
	else:
		return False

### LOAD GPX DATA ###
def parse_gps_from_gpx(gpxdata, smooth_elevation_size:int=5) -> list:
	'''
	parses gpx-file into a list of dict-encoded datapoints
	'''
	gpspoints = []
	first_valid_index = None
	for track in gpxdata.tracks:
		for segment in track.segments:
			for p_i in range(len(segment.points)):
				point = segment.points[p_i]
				# ensure coordinates are not (0,0).
				# This happens sometimes as default values, but since the position is in the middle of the ocean,
				# we can always dismiss the catapoint in this case:
				if abs(point.latitude) > 1 and abs(point.longitude) > 1:
					if first_valid_index is None:
						first_valid_index = p_i
					if smooth_elevation_size>0:
						# get average of last three datapoints:
						smoothing_start = max(p_i-smooth_elevation_size, first_valid_index)
						smoothing_amount = p_i-smoothing_start+1
						elevation = sum([segment.points[j].elevation for j in range(smoothing_start, p_i+1)])/smoothing_amount
					else:
						elevation = point.elevation
					gpspoints.append({"latitude": point.latitude, "longitude": point.longitude, "elevation": elevation, "timestamp": point.time})
	return gpspoints

def load_gpx_file(filepath) -> tuple:
	# returns list of dictionaries with keys ["latitude", "longitude", "elevation")
	gpx_file = open(filepath, 'r')
	gpxdata = gpxpy.parse(gpx_file)
	metadata = {
		"name": gpxdata.tracks[0].name,
		"time": gpxdata.time
		}
	i = 0
	while gpxdata.tracks[0].segments[0].points[i].latitude < 1 or gpxdata.tracks[0].segments[0].points[i].longitude < 1:
		i += 1
	metadata["start_latitude"] = gpxdata.tracks[0].segments[0].points[i].latitude
	metadata["start_longitude"] = gpxdata.tracks[0].segments[0].points[i].longitude
	return (gpxdata, metadata)