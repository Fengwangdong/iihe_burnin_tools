#!/usr/bin/env python3

import time
import datetime
import sys
import os
import re

from PyQt5.QtWidgets import (
    QApplication,
    QMessageBox,
)

from PyQt5.QtCore import QProcess, QTimer


# ============================================================
# Configuration
# ============================================================

SETUP_FILE = (
    "/home/BI2/otsdaq-cms-burninbox-data_20260902/SetupFiles/BurninBoxSetup.sh"
)

DEWPOINT_FILE = "/home/BI2/tmp/dewpoint.txt"

DEWPOINT_LIMIT = -20.0

# Read dew point every 60 seconds
DEWPOINT_INTERVAL = 60 * 1000  # milliseconds


file_dir = os.path.dirname(os.path.abspath(__file__))

sys.path.append(
    os.path.join(
        file_dir,
        '/home/BI2/burintools/analysisTools/uploaderInterface/gabrielClient'
    )
)

from GabrielClient import GabrielClient


# ------------------------------------------------------------
def timestamp_to_str(timestamp):
    """
    Convert local timestamps to GABRIEL time strings.
    GABRIEL time is ISO 8601 UTC format with trailing Z.
    """

    dt_utc = datetime.datetime.fromtimestamp(
        timestamp,
        datetime.timezone.utc
    )

    time_str = dt_utc.isoformat()

    # Add trailing Z
    time_str += 'Z'

    return time_str


# ============================================================
# Main application
# ============================================================

class GetReadyForBurnin:

    def __init__(self):

        self.app = QApplication(sys.argv)

        self.process = None

        # Timer for periodic dew-point readings
        self.dewpoint_timer = QTimer()

        self.dewpoint_timer.setInterval(DEWPOINT_INTERVAL)

        self.dewpoint_timer.timeout.connect(
            self.read_dewpoint
        )

        # Keep a reference to the information window
        self.msg = None

        # Delete dewpoint.txt when the program exits
        self.app.aboutToQuit.connect(
            self.cleanup
        )

        # ----------------------------------------------------
        # Start the lock-on operation ONCE
        # ----------------------------------------------------

        self.lock_burnin_box()
        #time.sleep(3)


    # ========================================================
    # Step 1: Lock Burn-in box
    # ========================================================

    def lock_burnin_box(self):

        print("Locking Burn-in box...")

        # Make sure output directory exists
        os.makedirs(
            os.path.dirname(DEWPOINT_FILE),
            exist_ok=True
        )

        # Remove old dew point file
        if os.path.exists(DEWPOINT_FILE):

            try:
                os.remove(DEWPOINT_FILE)

            except Exception as e:

                self.show_error(
                    f"Cannot remove old dewpoint.txt:\n{e}"
                )

                return

        # Execute commands in the same Bash shell:
        #
        # 1. Source BurninBoxSetup.sh
        # 2. lock-on
        # 3. Wait 3 seconds
        # 4. Read dew point
        #
        bash_command = (
            f"source '{SETUP_FILE}' && "
            "CommandBurninBoxController lock-on && "
            "sleep 3 && "
            f"CommandBurninBoxController read-dewpoint "
            f"> '{DEWPOINT_FILE}'"
        )

        # Launch a new GNOME terminal
        self.process = QProcess()

        self.process.finished.connect(
            self.dewpoint_command_finished
        )

        self.process.start(
            "gnome-terminal",
            [
                "--wait",
                "--title=Lock Burn-in Box",
                "--",
                "bash",
                "-c",
                bash_command,
            ]
        )


    # ========================================================
    # Step 2: First dew-point reading after lock
    # ========================================================

    def dewpoint_command_finished(
        self,
        exit_code,
        exit_status
    ):

        print("Lock-on and dew point command finished.")

        # Check command exit status
        if exit_code != 0:

            self.show_error(
                "Failed to lock the Burn-in box or read dew point.\n"
                "Please check the Burn-in Box controller."
            )

            return

        # Check whether dewpoint.txt exists
        if not os.path.isfile(DEWPOINT_FILE):

            self.show_error(
                "Dew point file was not created.\n"
                "Please check the Burn-in Box controller."
            )

            return

        # Read and process the dew point
        self.process_dewpoint()

        # If dew point is still too high, start the
        # one-minute periodic monitoring.
        #
        # process_dewpoint() will stop the timer automatically
        # if dew point reaches the acceptable limit.

        if self.msg is not None and self.dewpoint_timer.isActive() is False:

            # Check current displayed state
            if hasattr(self, "current_dewpoint"):

                if self.current_dewpoint > DEWPOINT_LIMIT:

                    print(
                        "Dew point is still too high."
                    )

                    self.dewpoint_timer.start()

                    print(
                        "Started continuous dew-point monitoring "
                        "every 60 seconds."
                    )


    # ========================================================
    # Step 3: Read dew point every minute
    # ========================================================

    def read_dewpoint(self):

        print("\nReading dew point...")

        # Prevent another command if one is still running
        if self.process is not None:

            if self.process.state() != QProcess.NotRunning:

                print(
                    "Previous dew-point command is still running."
                )

                return

        # Remove previous result
        if os.path.exists(DEWPOINT_FILE):

            try:
                os.remove(DEWPOINT_FILE)

            except Exception as e:

                print(
                    f"Cannot remove old dewpoint.txt: {e}"
                )

                return

        # IMPORTANT:
        # Do NOT lock the Burn-in box again here.
        #
        # Only read dew point.

        bash_command = (
            f"source '{SETUP_FILE}' && "
            f"CommandBurninBoxController read-dewpoint "
            f"> '{DEWPOINT_FILE}'"
        )

        self.process = QProcess()

        self.process.finished.connect(
            self.periodic_dewpoint_command_finished
        )

        self.process.start(
            "gnome-terminal",
            [
                "--wait",
                "--title=Read Dew Point",
                "--",
                "bash",
                "-c",
                bash_command,
            ]
        )


    # ========================================================
    # Step 4: Process periodic dew-point reading
    # ========================================================

    def periodic_dewpoint_command_finished(
        self,
        exit_code,
        exit_status
    ):

        print("Dew-point reading finished.")

        if exit_code != 0:

            print(
                "Failed to read dew point."
            )

            return

        if not os.path.isfile(DEWPOINT_FILE):

            print(
                "Dew point file was not created."
            )

            return

        self.process_dewpoint()


    # ========================================================
    # Step 5: Extract dew point, upload and update window
    # ========================================================

    def process_dewpoint(self):

        # Read the complete file
        try:

            with open(DEWPOINT_FILE, "r") as f:
                content = f.read()

        except Exception as e:

            print(
                f"Cannot read dewpoint.txt: {e}"
            )

            return

        # Extract all returned dew point values
        #
        # Handles:
        # Returned message: -43.5
        # Returned message: +21.93
        # Returned message: -20
        #
        # Use the LAST returned value.

        matches = re.findall(
            r"Returned message:\s*([+-]?\d+(?:\.\d+)?)",
            content
        )

        if not matches:

            print(
                "Cannot extract dew point from dewpoint.txt."
            )

            return

        # Convert the last dew point value to float
        try:

            dewpoint = float(matches[-1])

        except ValueError:

            print(
                "Invalid dew point value."
            )

            return

        self.current_dewpoint = dewpoint

        print(
            f"Dew point: {dewpoint:.2f} °C"
        )


        # ====================================================
        # Upload to GABRIEL
        # ====================================================

        try:

            dewpointToUpload = [dewpoint]

            # Current local timestamp
            local_datetime = datetime.datetime.now()

            times = [
                timestamp_to_str(
                    local_datetime.timestamp()
                )
            ]

            client = GabrielClient(verbose=2)

            client.login()

            print(
                "Uploading dew point to Gabriel ..."
            )

            client.create_env_log(
                'Burn-In',
                'Dewpoint',
                dewpointToUpload,
                times
            )

            client.close()

            print(
                f"Uploaded! "
                f"Dewpoint={dewpoint:.2f} °C "
                f"at {local_datetime.strftime('%Y-%m-%d %H:%M:%S')}"
            )

        except Exception as e:

            print(
                f"Failed to upload dew point to Gabriel: {e}"
            )


        # ====================================================
        # Update operator information window
        # ====================================================

        self.update_dewpoint_window(dewpoint)


        # ====================================================
        # Check whether dew point is now acceptable
        # ====================================================

        if dewpoint <= DEWPOINT_LIMIT:

            print(
                "Dew point is OK. "
                "Stopping continuous monitoring."
            )

            # Stop future readings
            self.dewpoint_timer.stop()


        else:

            print(
                "Dew point is still too high. "
                "Monitoring continues."
            )


    # ========================================================
    # Step 6: Update information window
    # ========================================================

    def update_dewpoint_window(self, dewpoint):

        # Create the window the first time
        if self.msg is None:

            self.msg = QMessageBox()

            self.msg.setWindowTitle(
                "Burn-in Box Ready Check"
            )

            self.msg.setIcon(
                QMessageBox.Information
            )

            self.msg.setText(
                "Burn-in box is locked, please use your hand to clamp the e-lock to tight!"
            )

            # Keep the window open
            self.msg.setStandardButtons(
                QMessageBox.NoButton
            )

            # If operator closes the window using the X,
            # stop the monitoring.
            self.msg.finished.connect(
                self.operator_closed_window
            )

            self.msg.show()


        # ----------------------------------------------------
        # Dew point still too high
        # ----------------------------------------------------

        if dewpoint > DEWPOINT_LIMIT:

            self.msg.setInformativeText(
                f"Dew point: {dewpoint:.2f} °C\n\n"
                "Dew point is too high.\n"
                "DO NOT start the Burn-in run!\n"
                "Please keep this window open and await the dew point to decrease!\n"
                "You can monitor the dewpoint from this window or GABRIEL (burn-in dashboard)"
            )


        # ----------------------------------------------------
        # Dew point is OK
        # ----------------------------------------------------

        else:

            self.msg.setInformativeText(
                f"Dew point: {dewpoint:.2f} °C\n\n"
                "Dew point is OK to start the Burn-in run!\n"
                "Please close this window"
            )

            self.msg.setStandardButtons(
                QMessageBox.Ok
            )

            self.msg.exec_()

            self.app.quit()

    # ========================================================
    # Step 7: Operator closes the information window
    # ========================================================

    def operator_closed_window(self):

        print(
            "Operator closed the information window."
        )

        # Stop monitoring
        self.dewpoint_timer.stop()

        # Exit application
        self.app.quit()


    # ========================================================
    # Error message
    # ========================================================

    def show_error(self, message):

        msg = QMessageBox()

        msg.setIcon(
            QMessageBox.Critical
        )

        msg.setWindowTitle(
            "Burn-in Box Error"
        )

        msg.setText(message)

        msg.setStandardButtons(
            QMessageBox.Ok
        )

        msg.exec_()

        self.app.quit()


    # ========================================================
    # Cleanup: Delete dewpoint.txt
    # ========================================================

    def cleanup(self):

        # Stop timer
        if hasattr(self, "dewpoint_timer"):

            self.dewpoint_timer.stop()

        # Delete temporary file
        if os.path.exists(DEWPOINT_FILE):

            try:

                os.remove(DEWPOINT_FILE)

                print(
                    f"Deleted: {DEWPOINT_FILE}"
                )

            except Exception as e:

                print(
                    f"Could not delete dewpoint.txt: {e}"
                )


# ============================================================
# Run application
# ============================================================

if __name__ == "__main__":

    window = GetReadyForBurnin()

    sys.exit(
        window.app.exec_()
    )
