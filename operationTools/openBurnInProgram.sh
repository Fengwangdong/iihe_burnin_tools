#!/bin/bash

killall -9 RunController

# ============================================================
# Terminal 1: BurninBoxController
# ============================================================

gnome-terminal \
    --title="BurninBoxController" \
    -- bash -c '
        source /home/BI2/otsdaq-cms-burninbox-data_20260902/SetupFiles/BurninBoxSetup.sh
        BurninBoxController
        exec bash
    ' &


# ============================================================
# Terminal 2: OTSDAQ
# ============================================================
sleep 5

gnome-terminal \
    --title="OTSDAQ" \
    -- bash -c '
        source /home/BI2/otsdaq-cms-burninbox-data_20260902/SetupFiles/BurninBoxSetup.sh
        ots
        exec bash
    ' &


# ============================================================
# Open Firefox to OTSDAQ webpage
# ============================================================

sleep 15
firefox "http://localhost:2015/urn:xdaq-application:lid=200/#1000" &


# ============================================================
# Open GECO for LVHV monitor/operation
# ============================================================

sleep 3
/var/lib/snapd/snap/bin/caengeco2020 &
