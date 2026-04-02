import math
import requests
import gpxpy
import gpxpy.gpx
import os
import csv
import time
import sys
from ortools.constraint_solver import routing_enums_pb2
from ortools.constraint_solver import pywrapcp

# --- 1. COORDINATE MATH ---
def tile_to_gps(x, y, zoom=14):
    n = 2.0 ** zoom
    lon = x / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    return (lon, lat)

def get_tile_bounds(tx, ty, zoom=14):
    nw = tile_to_gps(tx, ty, zoom)
    se = tile_to_gps(tx + 1, ty + 1, zoom)
    return {"min_lon": min(nw[0], se[0]), "max_lon": max(nw[0], se[0]),
            "min_lat": min(nw[1], se[1]), "max_lat": max(nw[1], se[1])}

def is_point_in_tile(lon, lat, bounds):
    return bounds["min_lon"] <= lon <= bounds["max_lon"] and bounds["min_lat"] <= lat <= bounds["max_lat"]

# --- 2. ROAD SNAPPING & SEARCH ---
def find_valid_road_points(tx, ty, zoom=14):
    bounds = get_tile_bounds(tx, ty, zoom)
    valid_points = []
    # Corners: NW, NE, SE, SW in tile-fractional coordinates
    corners = [(0,0), (1,0), (1,1), (0,1)]
    
    for cx, cy in corners:
        for step in range(1, 6): # Try 2%, 4%, 6%, 8%, 10% inward
            eps = step * 0.02
            curr_x = tx + cx + (0.5 - cx) * eps
            curr_y = ty + cy + (0.5 - cy) * eps
            test_lon, test_lat = tile_to_gps(curr_x, curr_y, zoom)
            
            # url = f"http://router.project-osrm.org/nearest/v1/cycling/{test_lon},{test_lat}?number=1"
            # url = f"http://osrm:5000/nearest/v1/cycling/{test_lon},{test_lat}?number=1"
            url = f"{OSRM_BASE}/nearest/v1/cycling/{test_lon},{test_lat}"
            params = {
                "number": 1,
                # "exclude": "motorway",
                # "radiuses": 10 # Small radius (10m) ensures we find a road nearby
            }
            # url = {f"http://osrm:5000/nearest/v1/cycling/{test_lon},{test_lat}?"
            #     f"number=1&exclude=motorway,trunk"
            # }
            try:
                r = requests.get(url, params=params).json()
                if r['code'] == 'Ok':
                    p = r['waypoints'][0]['location']
                    if is_point_in_tile(p[0], p[1], bounds):
                        if p not in valid_points: valid_points.append(tuple(p))
                        break # Found a road for this corner, move to next corner
            except (requests.RequestException, KeyError, TypeError, ValueError):
                continue
    return valid_points

# --- 3. MATRIX & SOLVER ---
OSRM_BASE = os.getenv("OSRM_URL", "http://osrm:5000")
REQUEST_TIMEOUT = int(os.getenv("OSRM_REQUEST_TIMEOUT_SECONDS", "300"))
# OR-Tools needs finite ints; OSRM returns null when no route exists
NO_ROUTE_M = int(os.getenv("OSRM_NO_ROUTE_METERS", "2000000000"))
TABLE_CHUNK = int(os.getenv("OSRM_TABLE_CHUNK", "80"))
# Must be >= 2 * TABLE_CHUNK (same as docker --max-table-size if you change it)
MAX_TABLE_COORDS = int(os.getenv("OSRM_MAX_TABLE_COORDS", "512"))


def _coords_url_segment(coords):
    return ";".join(f"{c[0]},{c[1]}" for c in coords)


def _dist_to_cost(d):
    if d is None:
        return NO_ROUTE_M
    return int(min(float(d), NO_ROUTE_M))


def _osrm_table_block(coords, sources=None, destinations=None):
    url = f"{OSRM_BASE}/table/v1/cycling/{_coords_url_segment(coords)}"
    params = {"annotations": "distance"}
    if sources is not None:
        params["sources"] = ";".join(str(i) for i in sources)
    if destinations is not None:
        params["destinations"] = ";".join(str(i) for i in destinations)
    r = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
    r.raise_for_status()
    body = r.json()
    if body.get("code") != "Ok":
        raise RuntimeError(
            f"OSRM table error: {body.get('code')} — {body.get('message', '')}"
        )
    return body["distances"]


def _chunk_ranges(n, chunk):
    ranges = []
    s = 0
    while s < n:
        e = min(s + chunk, n)
        ranges.append((s, e))
        s = e
    return ranges


def get_matrix(all_coords):
    """Build full N×N distance matrix using batched OSRM Table requests."""
    n = len(all_coords)
    if n == 0:
        return []
    chunk = max(1, TABLE_CHUNK)
    if 2 * chunk > MAX_TABLE_COORDS:
        chunk = max(1, MAX_TABLE_COORDS // 2 - 1)

    matrix = [[NO_ROUTE_M] * n for _ in range(n)]
    for i in range(n):
        matrix[i][i] = 0

    ranges = _chunk_ranges(n, chunk)
    num_chunks = len(ranges)
    print(
        f"Distance matrix: {n} nodes, chunk={chunk}, "
        f"~{num_chunks * num_chunks} OSRM table request(s)"
    )
    requests_done = 0
    try:
        for ci, (a0, a1) in enumerate(ranges):
            I = list(range(a0, a1))
            for cj, (b0, b1) in enumerate(ranges):
                if cj < ci:
                    continue
                J = list(range(b0, b1))
                if ci == cj:
                    sub = [all_coords[k] for k in I]
                    dists = _osrm_table_block(sub)
                    requests_done += 1
                    for ii, gi in enumerate(I):
                        for jj, gj in enumerate(I):
                            matrix[gi][gj] = _dist_to_cost(dists[ii][jj])
                else:
                    sub = [all_coords[k] for k in I + J]
                    src_i = list(range(len(I)))
                    dst_j = list(range(len(I), len(I) + len(J)))
                    dists_ij = _osrm_table_block(sub, sources=src_i, destinations=dst_j)
                    requests_done += 1
                    for ii, gi in enumerate(I):
                        for jj, gj in enumerate(J):
                            matrix[gi][gj] = _dist_to_cost(dists_ij[ii][jj])
                    src_j = dst_j
                    dst_i = src_i
                    dists_ji = _osrm_table_block(sub, sources=src_j, destinations=dst_i)
                    requests_done += 1
                    for jj, gj in enumerate(J):
                        for ii, gi in enumerate(I):
                            matrix[gj][gi] = _dist_to_cost(dists_ji[jj][ii])
    except requests.exceptions.RequestException as e:
        print(f"OSRM Table HTTP error (check map coverage / Belgium extract): {e}")
        return []
    except RuntimeError as e:
        print(e)
        return []

    print(f"Finished {requests_done} table request(s).")
    return matrix


def solve_route(matrix, groups, start_node, end_node):
    # manager now takes [start_node] and [end_node] as lists
    manager = pywrapcp.RoutingIndexManager(len(matrix), 1, [start_node], [end_node])
    routing = pywrapcp.RoutingModel(manager)
    
    def dist_cb(i, j): 
        return int(matrix[manager.IndexToNode(i)][manager.IndexToNode(j)])
    
    transit_idx = routing.RegisterTransitCallback(dist_cb)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_idx)
    
    for group in groups:
        # We use a very high penalty (1,000,000) to force the solver to visit the tiles
        routing.AddDisjunction([manager.NodeToIndex(idx) for idx in group], 1000000, 1)
        
    search_params = pywrapcp.DefaultRoutingSearchParameters()
    search_params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    
    return routing.SolveWithParameters(search_params), manager, routing

def load_tiles_from_csv(file_path):
    """
    Expects a CSV with columns 'Tile_X' and 'Tile_Y'. 
    Adjust the column names based on your specific export file.
    """
    tiles = []
    with open(file_path, mode='r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Convert strings to integers
            tx = int(row['Tile_X'])
            ty = int(row['Tile_Y'])
            tiles.append((tx, ty))
    return tiles


# --- 4. MAIN EXECUTION ---
def main(tiles, home_gps, finish_gps, output_path):
    print("Checking if OSRM is ready...")
    while True:
        try:
            # Try a simple request to see if the server is up
            requests.get(f"{OSRM_BASE}/nearest/v1/cycling/4.7,50.8")
            print("OSRM is up and running!")
            break
        except requests.exceptions.ConnectionError:
            print("OSRM is still starting up... waiting 5 seconds.")
            time.sleep(5)
    
    # Step 1: Find all potential road points
    flat_coords = [home_gps]
    groups = []
    
    for tx, ty in tiles:
        pts = find_valid_road_points(tx, ty)
        if pts:
            groups.append(list(range(len(flat_coords), len(flat_coords) + len(pts))))
            flat_coords.extend(pts)
            
    # We add the finish point to the list so OSRM calculates distances to it
    flat_coords.append(finish_gps) 
    finish_index = len(flat_coords) - 1
    print(f"DEBUG: Total coordinates: {len(flat_coords)}")
    
    # Step 2: Get distances and solve
    matrix = get_matrix(flat_coords)
    n = len(flat_coords)
    if (
        not matrix
        or len(matrix) != n
        or any(len(row) != n for row in matrix)
    ):
        print("Could not build a distance matrix; aborting.")
        return

    solution, manager, routing = solve_route(
        matrix, groups, start_node=0, end_node=finish_index
    )

    # Step 3: Create GPX
    if not solution:
        print(
            "No feasible route found (disconnected tiles, missing roads, or try fewer tiles)."
        )
        return

    gpx = gpxpy.gpx.GPX()
    track = gpxpy.gpx.GPXTrack()
    gpx.tracks.append(track)
    segment = gpxpy.gpx.GPXTrackSegment()
    track.segments.append(segment)

    index = routing.Start(0)
    ordered_pts = []
    while not routing.IsEnd(index):
        ordered_pts.append(flat_coords[manager.IndexToNode(index)])
        index = solution.Value(routing.NextVar(index))
    ordered_pts.append(finish_gps)

    for i in range(len(ordered_pts) - 1):
        p1, p2 = ordered_pts[i], ordered_pts[i + 1]
        url = (
            f"{OSRM_BASE}/route/v1/cycling/"
            f"{p1[0]},{p1[1]};{p2[0]},{p2[1]}"
        )
        r = requests.get(
            url,
            params={"overview": "full", "geometries": "geojson"},
            timeout=REQUEST_TIMEOUT,
        )
        r.raise_for_status()
        route_data = r.json()
        if route_data.get("code") != "Ok" or not route_data.get("routes"):
            print(
                f"OSRM route failed on leg {i + 1}/{len(ordered_pts) - 1}: "
                f"{route_data.get('code')} {route_data.get('message', '')}"
            )
            return
        for lon, lat in route_data["routes"][0]["geometry"]["coordinates"]:
            segment.points.append(gpxpy.gpx.GPXTrackPoint(lat, lon))

    with open(output_path, "w") as f:
        f.write(gpx.to_xml())
    print(f"Success! GPX saved to: {output_path}")

# Save the file to the mapped data volume
output_path = "/app/my_data/squadrat_optimal_route.gpx"
my_home = (4.699321, 50.859705) # Updated home location
finish_location = None  # Will default to my_home in main()
# Check if user provided home via command line: python tool.py 4.88 50.12
print(f"Number of arguments used: {len(sys.argv)}")
if len(sys.argv) >= 3:
    my_home = (float(sys.argv[1]), float(sys.argv[2]))
    print(f"Using custom home: {my_home}")
    
if len(sys.argv) >= 5:
    finish_location = (float(sys.argv[3]), float(sys.argv[4]))
    print(f"Using custom home: {my_home}")
    print(f"Using custom finish: {finish_location}")
else:
    finish_location = my_home
    print(f"Using home for both start and finish: {my_home}")
    
print(f"Using star coordinates: {my_home}")
print(f"Using finish coordinates: {finish_location}")
target_tiles = load_tiles_from_csv("/app/my_data/squadrats_tiles_to_connect.csv")
# target_tiles = [(8380, 5467), (8381, 5467), (8381, 5468), (8380, 5468)]
main(target_tiles, my_home, finish_location, output_path)