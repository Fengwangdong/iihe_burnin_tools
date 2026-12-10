#!/usr/bin/env python3

import sys
import os
import re
import subprocess

from PyQt5.QtWidgets import (
    QApplication,
    QMessageBox,
)
from PyQt5.QtCore import QProcess


# ============================================================
# Configuration
# ============================================================

SETUP_FILE = (
    "/home/BI2/otsdaq-cms-burninbox-data_20260902/SetupFiles/BurninBoxSetup.sh"
)

TEMP_FILE = "/home/BI2/tmp/temperature.txt"

TEMPERATURE_LIMIT = 19.0


# ============================================================
# Main application
# ============================================================

class SafeOpenFridge:

    def __init__(self):
        self.app = QApplication(sys.argv)

        self.process = None

        self.app.aboutToQuit.connect(self.cleanup)

        self.read_temperature_file()


    # --------------------------------------------------------
    # Step 1: Run read-temp in a new GNOME terminal
    # --------------------------------------------------------

    def read_temperature_file(self):

        # Make sure the output directory exists
        os.makedirs(os.path.dirname(TEMP_FILE), exist_ok=True)

        # Remove the old temperature file.
        # This prevents accidentally using an old temperature
        # if the new read-temp command fails.
        if os.path.exists(TEMP_FILE):
            os.remove(TEMP_FILE)

        print("Reading fridge temperature...")

        # Bash commands to execute in the new terminal
        bash_command = (
            f"source '{SETUP_FILE}' && "
            f"CommandBurninBoxController read-temp "
            f"> '{TEMP_FILE}'"
        )

        # Launch GNOME Terminal
        self.process = QProcess()

        self.process.finished.connect(
            self.temperature_command_finished
        )

        self.process.start(
            "gnome-terminal",
            [
                "--wait",
                "--title=Read Fridge Temperature",
                "--",
                "bash",
                "-c",
                bash_command,
            ]
        )


    # --------------------------------------------------------
    # Step 2: Read and extract temperature
    # --------------------------------------------------------

    def temperature_command_finished(self, exit_code, exit_status):

        print("Temperature command finished.")

        # Check if temperature file exists
        if not os.path.isfile(TEMP_FILE):

            self.show_error(
                "Temperature file was not created.\n"
                "Burn-in box will not be opened!"
            )

            return

        # Read the complete file
        try:
            with open(TEMP_FILE, "r") as f:
                content = f.read()

        except Exception as e:

            self.show_error(
                f"Cannot read temperature file:\n{e}\n\n"
                "Burn-in box will not be opened! You need to enable BurninBoxController before reading the temperature."
            )

            return

        # Extract the last number after "Returned message:"
        #
        # Handles:
        # Returned message: 21.93
        # Returned message: -21.93
        # Returned message: +21.93

        matches = re.findall(
            r"Returned message:\s*([+-]?\d+(?:\.\d+)?)",
            content
        )

        if not matches:

            self.show_error(
                "Cannot extract temperature from temperature.txt. You need to enable BurninBoxController before reading the temperature. \n"
                "Burn-in box will not be opened!"
            )

            return

        # Use the last returned temperature
        try:
            temperature = float(matches[-1])

        except ValueError:

            self.show_error(
                "Invalid temperature value.\n"
                "Burn-in box will not be opened!"
            )

            return

        print(f"Measured temperature: {temperature:.2f} C")

        # ----------------------------------------------------
        # Step 3: Temperature safety check
        # ----------------------------------------------------

        if temperature < TEMPERATURE_LIMIT:

            self.show_temperature_too_low(
                temperature
            )

        else:

            self.ask_hv_lv_confirmation(
                temperature
            )


    # --------------------------------------------------------
    # Step 4: Temperature too low
    # --------------------------------------------------------

    def show_temperature_too_low(self, temperature):

        msg = QMessageBox()

        msg.setIcon(QMessageBox.Warning)

        msg.setWindowTitle("Burn-in Box Safety Check")

        msg.setText(
            "Temperature is too low "
            f"({temperature:.2f} °C, below 19 °C).\n\n"
            "Burn-in box will not be opened!"
        )

        msg.setStandardButtons(QMessageBox.Ok)

        msg.exec_()

        self.app.quit()


    # --------------------------------------------------------
    # Step 5: Ask operator to check HV/LV
    # --------------------------------------------------------

    def ask_hv_lv_confirmation(self, temperature):

        msg = QMessageBox()

        msg.setIcon(QMessageBox.Question)

        msg.setWindowTitle("Check HV/LV Status")

        msg.setText(
            f"Temperature: {temperature:.2f} °C\n\n"
            "Have you checked that the HV/LV are OFF in GECO "
            "before open the Burn-in box ?"
        )

        yes_button = msg.addButton(
            "Yes",
            QMessageBox.YesRole
        )

        no_button = msg.addButton(
            "No",
            QMessageBox.NoRole
        )

        msg.exec_()

        clicked = msg.clickedButton()

        if clicked == yes_button:

            self.open_fridge()

        elif clicked == no_button:

            self.show_hv_lv_not_checked()


    # --------------------------------------------------------
    # Step 6: Operator clicks No
    # --------------------------------------------------------

    def show_hv_lv_not_checked(self):

        msg = QMessageBox()

        msg.setIcon(QMessageBox.Warning)

        msg.setWindowTitle("Burn-in Box Not Opened")

        msg.setText(
            "HV and LV status are not checked, "
            "Burn-in box will not be open"
        )

        msg.setStandardButtons(QMessageBox.Ok)

        msg.exec_()

        self.app.quit()


    # --------------------------------------------------------
    # Step 7: Run lock-off command
    # --------------------------------------------------------

    def open_fridge(self):

        print("HV/LV confirmed OFF.")
        print("Opening Burn-in box...")

        bash_command = (
            f"source '{SETUP_FILE}' && "
            "CommandBurninBoxController lock-off"
        )

        self.process = QProcess()

        self.process.finished.connect(
            self.lock_off_finished
        )

        self.process.start(
            "gnome-terminal",
            [
                "--wait",
                "--title=Open Burn-in Box",
                "--",
                "bash",
                "-c",
                bash_command,
            ]
        )
        time.sleep(1)


    # --------------------------------------------------------
    # Step 8: Show result
    # --------------------------------------------------------

    def lock_off_finished(self, exit_code, exit_status):

        if exit_code == 0:

            msg = QMessageBox()

            msg.setIcon(QMessageBox.Information)

            msg.setWindowTitle("Burn-in Box")

            msg.setText(
                "Burn-in box is open"
            )

            msg.setStandardButtons(QMessageBox.Ok)

            msg.exec_()

        else:

            self.show_error(
                "The lock-off command failed.\n"
                "Please check the Burn-in Box controller."
            )

            return

        self.app.quit()


    # --------------------------------------------------------
    # Error message
    # --------------------------------------------------------

    def show_error(self, message):

        msg = QMessageBox()

        msg.setIcon(QMessageBox.Critical)

        msg.setWindowTitle("Error")

        msg.setText(message)

        msg.setStandardButtons(QMessageBox.Ok)

        msg.exec_()

        self.app.quit()

    # --------------------------------------------------------
    # Cleanup: Delete temperature file
    # --------------------------------------------------------
    
    def cleanup(self):
    
        if os.path.exists(TEMP_FILE):
    
            try:
                os.remove(TEMP_FILE)
                print(f"Deleted: {TEMP_FILE}")
    
            except Exception as e:
                print(f"Could not delete temperature file: {e}")

# ============================================================
# Run
# ============================================================

if __name__ == "__main__":

    window = SafeOpenFridge()

    sys.exit(window.app.exec_())
