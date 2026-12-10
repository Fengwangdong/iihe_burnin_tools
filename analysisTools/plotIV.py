import ROOT
from ROOT import TFile
import argparse
from argparse import RawTextHelpFormatter
import sys, os
import re
import datetime

###############################################################################################
def getListOfKeys(directory):
    keys = directory.GetListOfKeys()
    return [key.GetName() for key in keys if directory.Get(key.GetName()).InheritsFrom("TDirectory")]

###############################################################################################
def getListOfOpticalGroups(directory, opticalGroupList):
    for key in directory.GetListOfKeys():
        obj = key.ReadObj()
        if obj.InheritsFrom("TDirectory"):  # If the object is a directory, recurse
            if key.GetName().find("OpticalGroup") == 0:
                #print("Optical group name: ", key.GetName())
                opticalGroupList.append(key.GetName())
            else:
                getListOfOpticalGroups(obj,opticalGroupList)  # Recursively copy its contents
    return 0

###############################################################################################
def getOpticalGroupNumber(name):
    #print(name)
    # Regular expression for dates in YYYY-MM-DD or similar formats
    match = re.search(r'OpticalGroup_(\d{1})', name)
    if match:
        return match[1]
    else:
        print("No way I can't match optical group: ", name)
        return None

###############################################################################################
def getGraphFromCanvas(canvas):
    for primitive in canvas.GetListOfPrimitives():
        if primitive.InheritsFrom("TGraph"):
            return primitive
    raise RuntimeError(f"Can't find TGraph in canvas: {canvas.GetName()}")

###############################################################################################
def extractModuleTemperature(graph, time):
    x = graph.GetX()
    y = graph.GetY()

    if graph.GetN() == 0:
        print("Error: no module temperature info in the monitor file!")
        return 1

    for n in range(graph.GetN()-1):
        lowtime = datetime.datetime.fromtimestamp(x[n])
        hightime = datetime.datetime.fromtimestamp(x[n+1])

        if lowtime <= time and hightime > time:
           print ("Monitor started at:", lowtime, "IV Measurement started at:", time, "Monitor ended at", hightime)
           return y[n]

        elif time < lowtime:
           print ("!!!!!!!!!!! WARNING: The IV measurement time start before the monitor time. I assume that you start from room temperature (20ºC).")
           print ("Monitor started at:", lowtime, "IV Measurement started at:", time, "Monitor ended at", hightime)
           return 20

    print ("temperature record is not completed, please check!")
    print ("Monitor started at:", lowtime, "Measurement started at:", time, "Monitor ended at", hightime)
    return 100

###############################################################################################
def extractIVCurve(iv_curve):
    graph = getGraphFromCanvas(iv_curve)
    x = graph.GetX()
    y = graph.GetY()

    voltage = []
    current = []
    inspec = 0

    if graph.GetN() == 0:
       print("Error: no module IV info in the power supply file!")
       return voltage, current, inspec

    i_600 = 0
    i_800 = 0

    offset = 0
    if y[0] < 0:
       print("Warning: HV bias current is negative at 0V! I am setting it to zero and offset all the subsequent points")
       offset = abs(y[0])

    for n in range(graph.GetN()):
        if x[n] == 600:
           i_600 = (y[n] + offset)*1000

        if x[n] == 800:
           i_800 = (y[n] + offset)*1000

        voltage.append(x[n])
        current.append((y[n]+offset)*1000)

    if max(voltage) < 800:
       print("Warning: IV didn't reach 800 (" + str(max(voltage)) + ") V, marking curve as bad!")

    elif i_800 > 12000:
       print("Warning: IV is above specs! Leakage current at 800V is " + str(i_800) + " nA!")

    elif i_600 > 8000:
       print("Warning: IV is above specs! Leakage current at 600V is " + str(i_600) + " nA!")

    else:
       inspec = 1

    return voltage, current, inspec

###############################################################################################
def produceIVCurveMeasurement(runList, bias):
    trackerFileRadix        = "TrackerHistos"
    trackerMonitorFileRadix = "BurninBoxHistos"
    powerSupplyFileRadix    = "PowerSuppliesHistos"
    trackerFilesDir         = "/home/BI2/otsdaq-cms-burninbox-data_20260902/OtsdaqData/BurninBoxOtsdaqData/TrackerHistos"
    burnInFilesDir          = "/home/BI2/otsdaq-cms-burninbox-data_20260902/OtsdaqData/BurninBoxOtsdaqData/BurninBoxHistos"


    spec_iv = []
    ivCurveData = []

    ###########################################################################################
    #Creating run list
    ###########################################################################################
    rangedFileList = runList.split(',')
    runList = []
    print("Printing Runs")
    for runs in rangedFileList:
        #print runs;
        if(runs.find('-') != -1):
            begin,end = runs.split('-')
        else:
            begin = end = runs
	    #print "B: " + begin + " E: " + end;
        if(int(begin) > int(end)):
            print("Range " + runs + " is not valid since the starting run is greater than the end run!")
            sys.exit()
        print(runs)
        for run in range(int(begin),int(end)+1):
            runList.append(str(run))

    #Analyzing files
    for run in runList:
        inputTrackerFileName = trackerFilesDir + "/" + trackerFileRadix + "_" + run + ".root"
        inputTrackerMonitorFileName = burnInFilesDir + "/" + trackerMonitorFileRadix + "_" + run + ".root"
        inputPowerSupplyFileName = burnInFilesDir + "/" + powerSupplyFileRadix + "_" + run + ".root"

        # Open the input ROOT file in read mode
        inputTrackerFile = TFile.Open(inputTrackerFileName, "READ")
        inputTrackerMonitorFile = TFile.Open(inputTrackerMonitorFileName, "READ")
        inputPowerSupplyFile = TFile.Open(inputPowerSupplyFileName, "READ")

        outputFileNamesList = []

        # Get the list of iterator-level directories in tracker file
        iterationDirs = getListOfKeys(inputTrackerFile)
        iterationDirs_IV = getListOfKeys(inputPowerSupplyFile.Get("PowerSupply"))
        moduleNames = []
        positions = []

        # Iterate over each iterator-level directory of Ph2_ACF output and create a new ROOT file
        for i, iterationDirName in enumerate(iterationDirs):
            if "vtrxoff" in iterationDirName in iterationDirName: continue #Discard the vtrxoff calibration
            #if iterationDirName == "Detector" : continue #Discard the Detector directory that is the same as the last iteration

            # Retrieve the directory from the input file
            iterationDirectory = inputTrackerFile.Get(iterationDirName)
            detectorDirectory = iterationDirectory.Get("Detector")
            opticalGroups = []
            getListOfOpticalGroups(detectorDirectory, opticalGroups)

            for opticalGroupName in opticalGroups:
                opticalGroupNumber = getOpticalGroupNumber(opticalGroupName)
                # Get the POTATO naming information
                moduleName = detectorDirectory.Get("Board_0/"+opticalGroupName+"/D_B(0)_NameId_OpticalGroup("+str(opticalGroupNumber)+")")
                positionNumber = int(opticalGroupNumber)+1
                if str(moduleName) not in moduleNames:
                   print(moduleName)
                   moduleNames.append(str(moduleName))
                   positions.append(positionNumber)

        # Iterate over each iterator-level directory of burn-in power supply output file
        for i, iterationDirName in enumerate(iterationDirs_IV):
            if iterationDirName == "Status" or iterationDirName == "IVCurves" : continue #Discard the Detector directory that is the same as the last iteration

            # Retrieve the directory from the input file
            iterationDirectory = inputPowerSupplyFile.Get("PowerSupply/" + iterationDirName)
            detectorDirectory = iterationDirectory.Get("IVCurves")
            dirName = str(iterationDirName)
            ivTime = dirName[9:]
            #print("IV curve measured at", ivTime)

            measureTime = datetime.datetime.strptime(ivTime, '%Y-%m-%d_%H-%M-%S')
            #UTCmeasureTime = datetime.datetime.strptime(ivTime, '%Y-%m-%d_%H-%M-%S')
            #measureTime = UTCmeasureTime + datetime.timedelta(hours=1)

            testTime = datetime.datetime.strptime(ivTime, '%Y-%m-%d_%H-%M-%S').timestamp()
            #UTCtestTime = datetime.datetime.strptime(ivTime, '%Y-%m-%d_%H-%M-%S')
            #testTime = (UTCtestTime + datetime.timedelta(hours=1)).timestamp()

            moduleTempCanvas = inputTrackerMonitorFile.Get("BurninBox/Status/FrameTemperature")
            moduleTempGraph = getGraphFromCanvas(moduleTempCanvas)
            moduletemperature = extractModuleTemperature(moduleTempGraph, measureTime)
            temperature = f"{moduletemperature:.0f}"

            for i,iModule in enumerate(positions):
                voltage = []
                current = []
                inspec = 0

                if iModule < 6:
                   moduleIndex = str(iModule) + "L" 
                else:
                   moduleIndex = str(iModule - 5) + "R"

                if detectorDirectory.Get("Module" + str(moduleIndex) + "_HV_IVCurve"):
                    iv_curve = detectorDirectory.Get("Module" + str(moduleIndex) + "_HV_IVCurve")
                else:
                    iv_curve = ROOT.TCanvas("Empty input", "Empty input")
                    print("ERROR:", moduleNames[iModule], "has invalid IV output!")

                print(iv_curve)
                try:
                    voltage, current, inspec = extractIVCurve(iv_curve)
                except:
                    voltage = [0,0]
                    current = [0,0]
                    inspec = 0

                for iv in range(len(voltage)):
                    ivCurveData.append([moduleNames[i], testTime, temperature, voltage[iv], current[iv], inspec])

        ############# Close all the input files to release the program ############
        ROOT.gROOT.GetListOfFiles().Remove(inputTrackerFile)
        ROOT.gROOT.GetListOfFiles().Remove(inputTrackerMonitorFile)
        ROOT.gROOT.GetListOfFiles().Remove(inputPowerSupplyFile)

    return ivCurveData
