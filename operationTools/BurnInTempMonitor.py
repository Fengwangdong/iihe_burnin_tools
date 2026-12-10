#!/usr/bin/env python3
import subprocess
import os
import csv
import time
import datetime
import requests
import sys
import json

# --------------------------------------------------------
# Configuration
# --------------------------------------------------------

############ Get the latest csv file of Burn-in log ###############
directory = "/home/BI2/BurninBoxLog"

result = subprocess.run(
    f"ls -t {directory}/*.csv",
    shell=True,
    capture_output=True,
    text=True
)

if result.returncode != 0:
    print("No CSV files found.")
    exit()

csv_files = result.stdout.strip().split('\n')

#print("CSV files:")
#for f in csv_files:
#    print(f)

latest_csv = csv_files[0]
print(f"\n Start Monitoring the Latest CSV: {latest_csv}")

CSV_FILE = latest_csv

WEBHOOK_URL = "https://mattermost.web.cern.ch/hooks/5duufkqidtdxbjswefb9xp8fzh"

CHECK_INTERVAL = 60      # seconds

file_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(file_dir, '/home/BI2/burintools/analysisTools/uploaderInterface/gabrielClient'))
from GabrielClient import GabrielClient

# --------------------------------------------------------
def timestamp_to_str(timestamp):
    '''
    Convert local timestamps to GABRIEL time strings.
    GABRIEL time is ISO 8601 format (UTC+00:00 -> trailing Z).
    '''
    dt_utc = datetime.datetime.fromtimestamp(timestamp, datetime.timezone.utc)
    #dt_utc = datetime.datetime.utcfromtimestamp(timestamp)
    #import pytz
    #tz_bru = pytz.timezone('Europe/Brussels')
    #dt_bru = tz_bru.localize(dt_utc)

    # Convert to ISO 8601 format
    time_str = dt_utc.isoformat()

    # Add trailing Z (for UTC+00:00)
    # datetime does not add this,
    # as by default it is time zone blind
    time_str += 'Z'

    return time_str

# --------------------------------------------------------
def check_file_timeout(csv_file, timeout=300):
    """
    Exit if the CSV file has not been modified for 'timeout' seconds.
    """
    last_modified = os.path.getmtime(csv_file)

    if time.time() - last_modified > 600:
        print(f"{csv_file} has not been updated for more than 10 minutes. The program seems completed! Nothing to monitor.")
        return True

    if (time.time() - last_modified > timeout) and (time.time() - last_modified < 600):
        print(f"{csv_file} has not been updated for {timeout} seconds.")
        send_mattermost(
            f"🚨 Burn-in Run seems completed! Please verify on the program interface. \n"
        )
        return True
    return False

def send_mattermost(message):

    payload = {
        "text": message
    }

    try:
        requests.post(
            WEBHOOK_URL,
            json=payload,
            timeout=10
        )
        print("Mattermost message sent.")

    except Exception as e:
        print(e)


def get_last_complete_line(csv_file):
    """Return the last complete line of the CSV file."""
    try:
        with open(csv_file, "r") as f:
            lines = f.readlines()

        if not lines:
            return None

        # Ignore a line that is still being written
        if not lines[-1].endswith("\n"):
            if len(lines) < 2:
                return None
            return lines[-2].strip()

        return lines[-1].strip()

    except Exception as e:
        print(f"Failed to read latest CSV line: {e}")
        return None


def monitor():
    in_error = False
    last_uploaded_line = None

    while not os.path.exists(CSV_FILE):
        print("Waiting for file...")
        time.sleep(5)

    while True:

        # Check whether the CSV has stopped updating
        if check_file_timeout(CSV_FILE, 300):
            return

        # Get the latest complete CSV line
        line = get_last_complete_line(CSV_FILE)

        if not line:
            time.sleep(60)
            continue

        # Don't upload the same line repeatedly
        if line == last_uploaded_line:
            print("No new CSV line. Waiting...")
            time.sleep(60)
            continue

        last_uploaded_line = line

        row = next(csv.reader([line]))

        if len(row) < 14:
            time.sleep(60)
            continue

        bathTemperature = [float(row[11])]
        frameTemperature = [float(row[13])]
        dewpoint = [float(row[8])]

        # Use the CSV timestamp
        csv_timestamp = row[0].strip()

        csv_datetime = datetime.datetime.strptime(
            csv_timestamp,
            "%Y-%m-%d %H:%M:%S"
        )

        times = [timestamp_to_str(csv_datetime.timestamp())]

        try:
            client = GabrielClient(verbose=2)
            client.login()

            print("Uploading latest temperatures to Gabriel ...")

            client.create_env_log(
                'Burn-In',
                'Bath temperature',
                bathTemperature,
                times
            )

            client.create_env_log(
                'Burn-In',
                'Probe temperature',
                frameTemperature,
                times
            )

            client.create_env_log(
                'Burn-In',
                'Dewpoint',
                dewpoint,
                times
            )

            client.close()

            print(
                f"Uploaded: {csv_timestamp} | "
                f"Bath={bathTemperature[0]} | "
                f"Probe={frameTemperature[0]} | "
                f"Dewpoint={dewpoint[0]}"
            )

        except Exception as e:
            print(f"Failed to upload temperatures to Gabriel: {e}")

        # Error monitoring
        state = row[1].strip()

        if state == "Error":
            timestamp = row[0]

            if not in_error:
                send_mattermost(
                    f"🚨 ERROR detected in Burn-in temperature monitor system, please investigate! @fengwang \n"
                    f"Time: {timestamp}\n"
                    f"State: {state}"
                )

                in_error = True
                print("Error detected:", timestamp)

        else:
            in_error = False

        # Wait one minute before checking the CSV again
        time.sleep(60)

if __name__ == "__main__":
    monitor()
