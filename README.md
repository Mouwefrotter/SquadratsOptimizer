# 🚴 Squadrat Route Optimizer

This tool helps you plan the most efficient cycling route to connect a specific set of Squadrat tiles, starting and ending at your home.

### Prerequisites
* **Docker & Docker Desktop**: [Download here](https://www.docker.com/products/docker-desktop/)
* **Memory**: Ensure Docker has at least **4GB** of RAM allocated in *Settings > Resources*.

---

### Step 0: Get map_data
Download the map_data (Belgium for example) from the link you get and store it in the folder 'map_data'

### Step 1: Select Your Tiles
You can choose between a simple selector (no KML needed) and an advanced selector (shows visited KML).

**Option A (recommended): Simple tile selector - no KML required**
1. Open `my_data/get_tile_numbers_with_search.html` in your browser.
2. Use the map to find and **click the tiles** you want to visit.
3. Click **Export CSV**.
4. Move the downloaded file into the `my_data/` folder and rename it to: `squadrats_tiles_to_connect.csv`

**Option B: Tile selector with your visited KML overlay**
1. Go to [https://squadrats.com/map](https://squadrats.com/map). In the bottom-right corner, click the arrow-down button (hover text: **Download KML**) to download your KML.
2. Move the downloaded KML into the `my_data/` folder and rename it to `squadrats-tiles.kml`.
3. Serve `my_data/` via localhost (do not open this page with `file://`). From the project root you can run:

```bash
cd my_data
python -m http.server 8000
```

   (On Windows you can double-click `open_tile_selector_server.bat` instead.)

4. Open [http://localhost:8000/select_tiles_from_squadrats_map.html](http://localhost:8000/select_tiles_from_squadrats_map.html) in your browser.
5. Use the map to **click** the tiles you want, click **Export CSV**, then put/rename the file in `my_data/` as `squadrats_tiles_to_connect.csv`.

### Step 2: Start the Map Engine
Open your terminal in the project folder and run:
```bash
docker-compose up -d osrm
```

Wait about 30 seconds for the Belgium map to load into memory.

### Step 3: Run the Optimizer
For running the tool, there are three options.

**Option A: Start and Finish In Leuven**

You can just run the squadrat-app by typing:

```bash
# Format: docker-compose run squadrat-app [Longitude] [Latitude]
docker-compose run squadrat-app
```

**Option B: Start and Finish In specified location**
Run the tool by providing your "home" Longitude and Latitude oordinates. 

Provide your home Longitude and Latitude. If you do not provide anything, Leuven is chosen as starting place.

```bash
# Format: docker-compose run squadrat-app [Longitude] [Latitude]
docker-compose run squadrat-app 4.699321 50.859705
```

**Option C: Start and Finish In different locations**
Run the tool by providing your "start" and "finish" Longitude and Latitude oordinates. 

```bash
# Format: docker-compose run squadrat-app [Longitude] [Latitude]
docker-compose run squadrat-app 4.699321 50.859705 4.8 50.6
```

*Tip: If you aren't sure of your coordinates, you can find them by right-clicking your house on Google Maps.*

### Step 4: Get your Route
Once finished, a file named `squadrat_optimal_route.gpx` will appear in the my_data/ folder.

* **Viewing:** You can upload this file to [gpx.studio](https://gpx.studio/) to view the path.

> **💡 Pro Tip:** Install the `Squadrats` Chrome extension to visualize your GPX route directly over your existing squadrat grid on Strava or Dashboard.
> * **Download:** [Squadrats Chrome Extension](https://chromewebstore.google.com/detail/squadrats/pmoofmabackbdhkkfbmdaobokmclidbe)


### Troubleshooting & Cleanup
"Connection Refused": The Map Engine is still warming up. Wait 10 seconds and try Step 3 again.

"Access blocked" / "Referer is required" / KML does not load in tile selector:
- You are likely opening the HTML directly with `file://`.
- Start a local server in `my_data/` (`python -m http.server 8000`) and open via `http://localhost:8000/...`.
- Ensure `squadrats-2026-01-02.kml` is in the `my_data/` folder.

Finished? To free up your computer's memory, run:

```bash
docker-compose down
```