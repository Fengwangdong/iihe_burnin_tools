import ROOT
from ROOT import TFile
import argparse
from argparse import RawTextHelpFormatter
import sys, os
import re
import datetime
from POTATOBurninFormatter import POTATOBurninFormatter as formatter
import pytz

###############################################################################################
# Recursive function to copy directories and their contents
def copyDirectory(inputDir, outputDir, opticalGroupName):
    for key in inputDir.GetListOfKeys():
        obj = key.ReadObj()
        if obj.InheritsFrom("TDirectory"):  # If the object is a directory, recurse
            if key.GetName().find("OpticalGroup") != -1 and key.GetName().find(opticalGroupName) == -1:
               continue
            subdir = outputDir.mkdir(obj.GetName())  # Create a subdirectory in the output
            copyDirectory(obj, subdir, opticalGroupName)  # Recursively copy its contents
        elif obj.InheritsFrom("TObjString"):  # Special handling for TObjString
            outputDir.cd()  # Move to the current directory in the output file
            stringToCopy = ROOT.TObjString(obj.GetName())
            stringToCopy.Write(key.GetName())
        else:
            outputDir.cd()  # Move to the current directory in the output file
            obj.Write()  # Write the object (e.g., histograms, trees)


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
#example: Iteration_3_2024-07-12_11-22-55
def getIterationAndBeginTime(name):
    # Regular expression for dates in YYYY-MM-DD or similar formats
    match = re.search(r'Iteration_(\d{1,2}|\w+)_(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})', name)
    if match:
        return str(match[1]), match[2]
    else:
        print("No way I can't match: ", name)
        return None

###############################################################################################
def getOpticalGroupNumber(name):
    #print(name)
    # Regular expression for dates in YYYY-MM-DD or similar formats
    match = re.search(r'OpticalGroup_(\d{1})', name)
    if match:
        return match[1]
    else:
        print("No way I can't match: ", name)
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
           print ("Monitor started at:", lowtime, "Calibration started at:", time, "Monitor ended at", hightime)
           return y[n]

        elif time < lowtime:
           print ("!!!!!!!!!!! WARNING: The calibration time start before the monitor time. I assume that you start from room temperature (20ºC).")
           print ("Monitor started at:", lowtime, "Calibration started at:", time, "Monitor ended at", hightime)
           return 20

    print ("temperature record is not completed, please check!")
    print ("Monitor started at:", lowtime, "Calibration started at:", time, "Monitor ended at", hightime)
    return 100

###############################################################################################
def main():
    trackerFileRadix        = "TrackerHistos"
    trackerMonitorFileRadix = "BurninBoxHistos"
    trackerFilesDir         = "TrackerHistos"
    burnInFilesDir          = "BIhisto"
    outputFilesDir          = "OutputFiles"

    ###########################################################################################
    #Parsing Arguments
    ###########################################################################################
    parser = argparse.ArgumentParser(formatter_class=RawTextHelpFormatter)
    parser.add_argument("-r", "--RunList", required=True, type=str, help="Run list.\n"
    "Examples of run list:\n"
    "1 -> only Run1\n"
    "1-10 -> from Run1 to Run10\n"
    "1-10,20,30-35 -> from Run1 to Run10, Run20, from Run30 to Run35"
    )
    parser.parse_args()
    args = parser.parse_args()

    ###########################################################################################
    #Creating run list
    ###########################################################################################
    rangedFileList = args.RunList.split(',')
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

        # Open the input ROOT file in read mode
        inputTrackerFile = TFile.Open(inputTrackerFileName, "READ")
        inputTrackerMonitorFile = TFile.Open(inputTrackerMonitorFileName, "READ")

        outputFileNamesList = []

        # Get the list of iterator-level directories in tracker file
        iterationDirs = getListOfKeys(inputTrackerFile)

        # Iterate over each iterator-level directory and create a new ROOT file
        for i, iterationDirName in enumerate(iterationDirs):
            if iterationDirName == "Detector" : continue #Discard the Detector directory that is the same as the last iteration

             # Retrieve the directory from the input file
            iterationDirectory = inputTrackerFile.Get(iterationDirName)
            detectorDirectory = iterationDirectory.Get("Detector")
            opticalGroups = []
            getListOfOpticalGroups(detectorDirectory, opticalGroups)

            for opticalGroupName in opticalGroups:
                opticalGroupNumber = getOpticalGroupNumber(opticalGroupName)

                # Get the POTATO naming information
                moduleName = detectorDirectory.Get("Board_0/"+opticalGroupName+"/D_B(0)_NameId_OpticalGroup("+str(opticalGroupNumber)+")")
                print(moduleName)
                print("Calibration stopped at:", detectorDirectory.Get("CalibrationStopTimestamp_Detector").GetName())
                try:
                    testTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%y-%m-%d %H:%M:%S').strftime('%Y-%m-%d_%Hh%Mm%Ss')
                except:
                    testTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%Y-%m-%d %H:%M:%S').strftime('%Y-%m-%d_%Hh%Mm%Ss')
                #print("Calibration started at:", testTime)


                moduleTempCanvas = inputTrackerMonitorFile.Get("BurninBox/Status/FrameTemperature")
                moduleTempGraph = getGraphFromCanvas(moduleTempCanvas)
                try:
                    monitorTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%y-%m-%d %H:%M:%S')
                except:
                    monitorTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%Y-%m-%d %H:%M:%S')
                temp = extractModuleTemperature(moduleTempGraph, monitorTime)

                #opticalGroupsMonitor = []
                #getListOfOpticalGroups(detectorMonitorDirectory, opticalGroupsMonitor)

                #for opticalGroupMonitorName in opticalGroupsMonitor:
                #    opticalGroupMonitorNumber = getOpticalGroupNumber(opticalGroupMonitorName)

                #    if opticalGroupMonitorName == opticalGroupName:
                #       # Extract the temperature value from the monitor graphs
                #       print(opticalGroupMonitorName)
                #       moduleTempGraph = detectorMonitorDirectory.Get("Board_0/" + opticalGroupMonitorName + "/D_B(0)_LpGBT_DQM_LpGBTtemp_OpticalGroup("+str(opticalGroupMonitorNumber)+")")
                #       monitorTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%y-%m-%d %H:%M:%S')
                #       temp = extractModuleTemperature(moduleTempGraph, monitorTime)
                #       temp = f"+{temp:.2f}C" if temp > 0 else f"{temp:.2f}C"


                ph2acf = "v1-00" #FIXME

                # Copy the ROOT file to the POTATO directory and rename accordingly
                potato_file_name_convention = f"{moduleName}_{testTime}_{temp}_{ph2acf}"
                outputFileName = f"{outputFilesDir}/{potato_file_name_convention}.root"
                outputFileNamesList.append(outputFileName)

                # outputFileName = iterationDirName + "_" + opticalGroupName + ".root"

                outputFile = TFile.Open(outputFileName, "RECREATE")

                # Create a new directory in the output file with the same name
                outputDetectorDir = outputFile.mkdir("Detector")

                # Recursively copy the directory contents
                #print ("hahaha", opticalGroupName)
                copyDirectory(detectorDirectory, outputDetectorDir, opticalGroupName)

                # Write and close the output file
                #print("Writing file: ", outputFileName)
                #outputFile.Write()
                outputFile.Close()

        # Close the input file
        inputTrackerFile.Close()
        ### Done splitting files

        #print(outputFileNamesList)
        ### Now looping on all output files to add monitoring infos
        #formatter = formatter(outputFilesDir)
        #for outputFileName in outputFileNamesList:



############################################################################################
if __name__ == "__main__":
    main()
