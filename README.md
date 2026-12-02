# GPX Visualiser
Successor of https://github.com/Feathergunner/Activisualizer

Visualizing data from gpx-files:
- Plotting routes on maps: supports plotting multiple routes on a single map, and different colors for sets of routess.
- Freely configurable plots of distance, height, elevation gain, slope, and (if timestamps are contained in gpx-files) time, speed, pace.
- Animations of GPS-tracked activities.

## Examples
### Animation of a Single Activity
![example_animation](examples_and_screenshots/example_animation.gif "Animation")

### Map of Multiple Activities
Activities from two different athletes are displayed, one in red, the other in blue.
![example_map](examples_and_screenshots/example_map.png "Map")

### Plotting Activity Data
For example: elevation profile, total elevation gain, or pace. The x- and y-axes can be specified individually.
![example_profile_elevation](examples_and_screenshots/example_1_distance_elevation.png "Plot elevation profile")
![example_elevation_gain](examples_and_screenshots/example_2_time_elevationgain.png "Plot elevation gain")
![example_pace](examples_and_screenshots/example_3_distance_pace.png "Plot pace")

## The User Interface
All scripts can be used via a webinterface, with a local python-flask-server as backend.
To visualize an activity, gpx-files have to be added to the database in the "Upload" tab:
![screenshot_upload](examples_and_screenshots/screenshot_upload.png "Upload")
In the "Database" tab, you can see all database-entries:
![screenshot_database](examples_and_screenshots/screenshot_database.png "Database")
To create a plot, a subset of activities can be selected. This is simply done via the UI by specifying an athlete, an activity-type (e.g. 'running', 'hiking' or 'cycling'), and a date-range.
You also restrict the location of the activities, so you don't accidentally create a huge map that contains all of your hiking trips from all over the world (but if you really want to, you still can generate such a map).
![screenshot_map](examples_and_screenshots/screenshot_maps.png "Map")

## How To Start
1) Run `python App.py` to start a local flask server.
2) Open `127.0.0.1:5000` in a webbrowser.
3) Load your gpx-files (see instructions in webfrontend)
4) Create plots from your data (see instructions in webfrontend)

## Requirements
python 3.10-ish with packages:
- flask
- flask_sqlalchemy
- sqlalchemy
- gpxpy
- matplotlib
- numpy
- PIL
- shutil
- subprocess
- threading

and ffmpeg (to generate the animations).

## Known Bugs
- [ ] Recods parsing not always correct.
- [ ] Colorbar in plots not always correct.
- [ ] Progressbar not meaningful with new ActivityPlotter class

## Future Features / ToDos
### UI & Plots:
- [ ] Improve maps:
  - [ ] Make map margin (around plotted route) equal in all directions.
  - [ ] Labels for maps.
- [ ] Improve plots:
  - [ ] Improve design:
    - [ ] meaningful ticks (e.g. 0, 10, 20 instead of -2, 8.7, 17.2,...).
    - [ ] meaningful titles based on plot type and axes
  - [ ] Support aggregate multiple activities (e.g. monthly, yearly).
  - [x] Support more attributes (e.g. aggregated data).
  - [x] Lineplot/barplot/scatterplot depending on data.
  - [x] Meaningful colors.
- [ ] Generate distribution plots (e.g. barplot of activity-lengths quantities in 5km-bins)
- [ ] Generate sharepic-style reviews of activities.
- [ ] Progress bar for uploading activities.
- [ ] Improve Activity Page:
  - [ ] Preview image of activity on map (Generate preview image during GPX-file upload).
  - [ ] Directly plot tour animation from activity view.
  - [ ] Link from other pages to activity view wherever activities are listed.
- [ ] Track personal records on activities:
  - [ ] Display segments on maps.
  - [x] Improve record list: restrict displayed records, enable sorting.
  - [x] Plot record graphs.
- [x] Overview Page for Activities
- [x] Labels for animations.
- [x] More options for creating animations (multiple activities at once, zoomed-in map).
- [x] Improved progress bar (some processes need to provide more informations and stats).

### Code & Functionalities:  
- [ ] Improve and unify datastructures:
  - [x] Unify plotting functionalities in a single class.
  - [ ] Improve database integration and database code structure.
- [ ] Track personal records on activities:
  - [x] On generic distances (e.g. 5km, 20km, 21.1km, 42.2km).
  - [ ] On custom segments (create segments from gpx-files).
  - [ ] Records w.r.t. elevation gain (e.g. fastest time for 100m of elevation, independent of distance)
  - [ ] Records considering the full activity: longest distance, most elevation gain, longest duration
  - [ ] Parse activities for records during upload to database.
- [ ] Build a package with a straightforward-to-use installer.
- [ ] Support for more gpx-annotations (heartrate, cadence).
- [x] Database version tracking, to allow future database extensions.
- [x] QOL features: default parameters.
