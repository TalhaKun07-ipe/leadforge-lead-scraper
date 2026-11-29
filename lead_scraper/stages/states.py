"""Major city lists for US state-level expansion in Stage 1 discovery."""

from __future__ import annotations

US_STATE_CITIES: dict[str, list[str]] = {
    "alabama": ["Birmingham, AL", "Montgomery, AL", "Huntsville, AL", "Mobile, AL", "Tuscaloosa, AL"],
    "alaska": ["Anchorage, AK", "Fairbanks, AK", "Juneau, AK"],
    "arizona": ["Phoenix, AZ", "Tucson, AZ", "Mesa, AZ", "Chandler, AZ", "Scottsdale, AZ", "Gilbert, AZ"],
    "arkansas": ["Little Rock, AR", "Fort Smith, AR", "Fayetteville, AR", "Springdale, AR"],
    "california": ["Los Angeles, CA", "San Diego, CA", "San Jose, CA", "San Francisco, CA", "Fresno, CA", "Sacramento, CA"],
    "colorado": ["Denver, CO", "Colorado Springs, CO", "Aurora, CO", "Fort Collins, CO", "Boulder, CO"],
    "connecticut": ["Bridgeport, CT", "New Haven, CT", "Stamford, CT", "Hartford, CT", "Waterbury, CT"],
    "delaware": ["Wilmington, DE", "Dover, DE", "Newark, DE"],
    "florida": [
        "Miami, FL",
        "Orlando, FL",
        "Tampa, FL",
        "Jacksonville, FL",
        "Fort Lauderdale, FL",
        "St. Petersburg, FL",
        "Tallahassee, FL",
        "West Palm Beach, FL",
        "Sarasota, FL",
        "Gainesville, FL",
    ],
    "georgia": ["Atlanta, GA", "Augusta, GA", "Columbus, GA", "Savannah, GA", "Athens, GA", "Macon, GA"],
    "hawaii": ["Honolulu, HI", "Hilo, HI", "Kailua, HI"],
    "idaho": ["Boise, ID", "Meridian, ID", "Nampa, ID", "Idaho Falls, ID", "Pocatello, ID"],
    "illinois": ["Chicago, IL", "Aurora, IL", "Naperville, IL", "Rockford, IL", "Peoria, IL", "Springfield, IL"],
    "indiana": ["Indianapolis, IN", "Fort Wayne, IN", "Evansville, IN", "South Bend, IN", "Bloomington, IN"],
    "iowa": ["Des Moines, IA", "Cedar Rapids, IA", "Davenport, IA", "Sioux City, IA", "Iowa City, IA"],
    "kansas": ["Wichita, KS", "Overland Park, KS", "Kansas City, KS", "Topeka, KS", "Lawrence, KS"],
    "kentucky": ["Louisville, KY", "Lexington, KY", "Bowling Green, KY", "Owensboro, KY"],
    "louisiana": ["New Orleans, LA", "Baton Rouge, LA", "Shreveport, LA", "Lafayette, LA"],
    "maine": ["Portland, ME", "Lewiston, ME", "Bangor, ME"],
    "maryland": ["Baltimore, MD", "Frederick, MD", "Rockville, MD", "Annapolis, MD"],
    "massachusetts": ["Boston, MA", "Worcester, MA", "Springfield, MA", "Cambridge, MA", "Lowell, MA"],
    "michigan": ["Detroit, MI", "Grand Rapids, MI", "Warren, MI", "Ann Arbor, MI", "Lansing, MI"],
    "minnesota": ["Minneapolis, MN", "Saint Paul, MN", "Rochester, MN", "Duluth, MN", "Bloomington, MN"],
    "mississippi": ["Jackson, MS", "Gulfport, MS", "Southaven, MS", "Hattiesburg, MS"],
    "missouri": ["Kansas City, MO", "St. Louis, MO", "Springfield, MO", "Columbia, MO"],
    "montana": ["Billings, MT", "Missoula, MT", "Great Falls, MT", "Bozeman, MT"],
    "nebraska": ["Omaha, NE", "Lincoln, NE", "Bellevue, NE", "Grand Island, NE"],
    "nevada": ["Las Vegas, NV", "Henderson, NV", "Reno, NV", "Sparks, NV"],
    "new hampshire": ["Manchester, NH", "Nashua, NH", "Concord, NH"],
    "new jersey": ["Newark, NJ", "Jersey City, NJ", "Paterson, NJ", "Elizabeth, NJ", "Trenton, NJ"],
    "new mexico": ["Albuquerque, NM", "Las Cruces, NM", "Rio Rancho, NM", "Santa Fe, NM"],
    "new york": ["New York, NY", "Buffalo, NY", "Rochester, NY", "Syracuse, NY", "Albany, NY"],
    "north carolina": ["Charlotte, NC", "Raleigh, NC", "Greensboro, NC", "Durham, NC", "Winston-Salem, NC"],
    "north dakota": ["Fargo, ND", "Bismarck, ND", "Grand Forks, ND", "Minot, ND"],
    "ohio": ["Columbus, OH", "Cleveland, OH", "Cincinnati, OH", "Toledo, OH", "Akron, OH", "Dayton, OH"],
    "oklahoma": ["Oklahoma City, OK", "Tulsa, OK", "Norman, OK", "Broken Arrow, OK"],
    "oregon": ["Portland, OR", "Salem, OR", "Eugene, OR", "Gresham, OR", "Bend, OR"],
    "pennsylvania": ["Philadelphia, PA", "Pittsburgh, PA", "Allentown, PA", "Erie, PA", "Reading, PA"],
    "rhode island": ["Providence, RI", "Warwick, RI", "Cranston, RI"],
    "south carolina": ["Charleston, SC", "Columbia, SC", "North Charleston, SC", "Greenville, SC"],
    "south dakota": [
        "Sioux Falls, SD",
        "Rapid City, SD",
        "Aberdeen, SD",
        "Brookings, SD",
        "Watertown, SD",
        "Mitchell, SD",
        "Yankton, SD",
        "Pierre, SD",
        "Spearfish, SD",
        "Sturgis, SD",
    ],
    "tennessee": ["Nashville, TN", "Memphis, TN", "Knoxville, TN", "Chattanooga, TN", "Clarksville, TN"],
    "texas": ["Houston, TX", "San Antonio, TX", "Dallas, TX", "Austin, TX", "Fort Worth, TX", "El Paso, TX"],
    "utah": ["Salt Lake City, UT", "West Valley City, UT", "Provo, UT", "Ogden, UT"],
    "vermont": ["Burlington, VT", "South Burlington, VT", "Rutland, VT"],
    "virginia": ["Virginia Beach, VA", "Norfolk, VA", "Chesapeake, VA", "Richmond, VA", "Arlington, VA"],
    "washington": ["Seattle, WA", "Spokane, WA", "Tacoma, WA", "Vancouver, WA", "Bellevue, WA"],
    "west virginia": ["Charleston, WV", "Huntington, WV", "Morgantown, WV"],
    "wisconsin": ["Milwaukee, WI", "Madison, WI", "Green Bay, WI", "Kenosha, WI"],
    "wyoming": ["Cheyenne, WY", "Casper, WY", "Laramie, WY"],
}

STATE_ABBR_TO_NAME: dict[str, str] = {
    "al": "alabama", "ak": "alaska", "az": "arizona", "ar": "arkansas", "ca": "california",
    "co": "colorado", "ct": "connecticut", "de": "delaware", "fl": "florida", "ga": "georgia",
    "hi": "hawaii", "id": "idaho", "il": "illinois", "in": "indiana", "ia": "iowa",
    "ks": "kansas", "ky": "kentucky", "la": "louisiana", "me": "maine", "md": "maryland",
    "ma": "massachusetts", "mi": "michigan", "mn": "minnesota", "ms": "mississippi", "mo": "missouri",
    "mt": "montana", "ne": "nebraska", "nv": "nevada", "nh": "new hampshire", "nj": "new jersey",
    "nm": "new mexico", "ny": "new york", "nc": "north carolina", "nd": "north dakota", "oh": "ohio",
    "ok": "oklahoma", "or": "oregon", "pa": "pennsylvania", "ri": "rhode island", "sc": "south carolina",
    "sd": "south dakota", "tn": "tennessee", "tx": "texas", "ut": "utah", "vt": "vermont",
    "va": "virginia", "wa": "washington", "wv": "west virginia", "wi": "wisconsin", "wy": "wyoming",
}


def expand_location_queries(location: str) -> list[str]:
    """Expand a US state name/code into its major cities, or return [location] for a city."""
    cleaned = location.strip()
    if not cleaned:
        return []
    key = cleaned.lower().replace(", usa", "").replace(", us", "").strip()
    key = STATE_ABBR_TO_NAME.get(key, key)
    if key in US_STATE_CITIES:
        return list(US_STATE_CITIES[key])
    return [cleaned]
