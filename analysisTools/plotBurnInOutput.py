import ROOT
from ROOT import TFile
import argparse
from argparse import RawTextHelpFormatter
import sys, os
import re
import datetime
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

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

##############################################################################################
# calculate average and RMS values (noise)
def get_avg_rms(h):
    avg = 0
    min_val = h[0]
    max_val = h[0]
    for x in h:
      if x < min_val:
        min_val = x
      if x > max_val:
        max_val = x
      avg+=x

    avg/=len(h)
    rms = 0
    for x in h:
       rms+=(x-avg)**2
    rms/= len(h)
    rms = rms**0.5
    return(avg,rms,min_val,max_val)

##############################################################################################
def hist_to_list(h):
    return [h.GetBinContent(bb+1) for bb in range(h.GetNbinsX())]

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
def getListOfHybrids(directory):
    hybridList = []
    for key in directory.GetListOfKeys():
       obj = key.ReadObj()
       if obj.InheritsFrom("TDirectory"):  # If the object is a directory, recurse
           if key.GetName().find("Hybrid") == 0:
               hybridList.append(key.GetName())
    return hybridList

###############################################################################################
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
        print("No way I can't match optical group: ", name)
        return None

###############################################################################################
def getHybridNumber(name):
    match = re.search(r'Hybrid_(\d+)', name)
    if match:
        return match[1]
    else:
        print("No way I can't match hybrid ID: ", name)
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
def produceFullNoiseMeasurement(runList, bias):
    trackerFileRadix        = "TrackerHistos"
    trackerMonitorFileRadix = "BurninBoxHistos"
    trackerFilesDir         = "/home/BI2/otsdaq-cms-burninbox-data_20260902/OtsdaqData/BurninBoxOtsdaqData/TrackerHistos"
    burnInFilesDir          = "/home/BI2/otsdaq-cms-burninbox-data_20260902/OtsdaqData/BurninBoxOtsdaqData/BurninBoxHistos"
    #outputFilesDir          = "OutputFiles"

    noise_data = []
    open_channels = []
    spec_modules = []
    ###########################################################################################
    #Creating run list
    ###########################################################################################
    runString = str(runList)
    os.system("mkdir ./plots_run" + runString)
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

        # Open the input ROOT file in read mode
        inputTrackerFile = TFile.Open(inputTrackerFileName, "READ")
        inputTrackerMonitorFile = TFile.Open(inputTrackerMonitorFileName, "READ")

        outputFileNamesList = []

        # Get the list of iterator-level directories in tracker file
        iterationDirs = getListOfKeys(inputTrackerFile)

        # Iterate over each iterator-level directory and create a new ROOT file
        for i, iterationDirName in enumerate(iterationDirs):
            #if "vtrxoff" in iterationDirName in iterationDirName: continue #Discard the vtrxoff calibration
            if "vtrxoff" in iterationDirName or "configureonly" in iterationDirName: continue #Discard the vtrxoff calibration or configuration
            #if iterationDirName == "Detector" : continue #Discard the Detector directory that is the same as the last iteration

            # Retrieve the directory from the input file
            iterationDirectory = inputTrackerFile.Get(iterationDirName)
            detectorDirectory = iterationDirectory.Get("Detector")
            opticalGroups = []
            getListOfOpticalGroups(detectorDirectory, opticalGroups)

            for opticalGroupName in opticalGroups:
                opticalGroupNumber = getOpticalGroupNumber(opticalGroupName)

                open_thresh = 3
                noisy_thresh = 9

                nn_open = 0
                nn_noisy = 0

                nnoisy_thresh = 5
                nopen_thresh  = 5

                if bias >= 100:
                    noisy_thresh = 10

                if bias >= 350:
                    open_thresh = 3
                    noisy_thresh = 9

                # Get the POTATO naming information
                moduleName = detectorDirectory.Get("Board_0/"+opticalGroupName+"/D_B(0)_NameId_OpticalGroup("+str(opticalGroupNumber)+")")
                positionNumber = int(opticalGroupNumber)+1
                print(moduleName)
                #print("Calibration stopped at:", detectorDirectory.Get("CalibrationStopTimestamp_Detector").GetName())
                try:
                    testTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%y-%m-%d %H:%M:%S').strftime('%Y-%m-%d_%Hh%Mm%Ss')
                    #UTCtestTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%y-%m-%d %H:%M:%S')
                    #testTime = (UTCtestTime + datetime.timedelta(hours=1)).strftime('%Y-%m-%d_%Hh%Mm%Ss')

                    startTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%y-%m-%d %H:%M:%S').timestamp()
                    #UTCstartTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%y-%m-%d %H:%M:%S')
                    #startTime = (UTCstartTime + datetime.timedelta(hours=1)).timestamp()

                    stopTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStopTimestamp_Detector").GetName(), '%y-%m-%d %H:%M:%S').timestamp()
                    #UTCstopTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStopTimestamp_Detector").GetName(), '%y-%m-%d %H:%M:%S')
                    #stopTime = (UTCstopTime + datetime.timedelta(hours=1)).timestamp()
                
                except:
                    testTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%Y-%m-%d %H:%M:%S').strftime('%Y-%m-%d_%Hh%Mm%Ss')
                    #UTCtestTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%Y-%m-%d %H:%M:%S')
                    #testTime = (UTCtestTime + datetime.timedelta(hours=1)).strftime('%Y-%m-%d_%Hh%Mm%Ss')

                    startTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%Y-%m-%d %H:%M:%S').timestamp()
                    #UTCstartTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%Y-%m-%d %H:%M:%S')
                    #startTime = (UTCstartTime + datetime.timedelta(hours=1)).timestamp()

                    stopTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStopTimestamp_Detector").GetName(), '%Y-%m-%d %H:%M:%S').timestamp()
                    #UTCstopTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStopTimestamp_Detector").GetName(), '%Y-%m-%d %H:%M:%S')
                    #stopTime = (UTCstopTime + datetime.timedelta(hours=1)).timestamp()

                moduleTempCanvas = inputTrackerMonitorFile.Get("BurninBox/Status/FrameTemperature")
                moduleTempGraph = getGraphFromCanvas(moduleTempCanvas)
                try:
                    monitorTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%y-%m-%d %H:%M:%S')
                    #UTCmonitorTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%y-%m-%d %H:%M:%S')
                    #monitorTime = UTCmonitorTime + datetime.timedelta(hours=1)
                except:
                    monitorTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%Y-%m-%d %H:%M:%S')
                    #UTCmonitorTime = datetime.datetime.strptime(detectorDirectory.Get("CalibrationStartTimestamp_Detector").GetName(), '%Y-%m-%d %H:%M:%S')
                    #monitorTime = UTCmonitorTime + datetime.timedelta(hours=1)

                moduletemperature = extractModuleTemperature(moduleTempGraph, monitorTime)
                temperature = f"{moduletemperature:.0f}" + "ºC"
                temp = f"{moduletemperature:.0f}"

                hybrids = []
                hybrids = getListOfHybrids(detectorDirectory.Get("Board_0/" + opticalGroupName))
                for hybrid in hybrids:
                    hybridNumber = getHybridNumber(hybrid)
                    print ("Hybrid Number:", hybridNumber)
                    for side in ["Even","Odd"]:
                        if side == "Even":
                            try:
                                data = hist_to_list(detectorDirectory.Get("Board_0/" + opticalGroupName + "/" + hybrid + "/" +  "D_B(0)_O(" + str(opticalGroupNumber)+ ")_StripChannelNoise" + "Even" + "_Hybrid(" + str(hybridNumber) + ")"))
                            except:
                                data = hist_to_list(detectorDirectory.Get("Board_0/" + opticalGroupName + "/" + hybrid + "/" +  "D_B(0)_O(" + str(opticalGroupNumber)+ ")_StripChannelNoise" + "Bottom" + "_Hybrid(" + str(hybridNumber) + ")"))
                        if side == "Odd":
                            try:
                                data = hist_to_list(detectorDirectory.Get("Board_0/" + opticalGroupName + "/" + hybrid + "/" +  "D_B(0)_O(" + str(opticalGroupNumber)+ ")_StripChannelNoise" + "Odd" + "_Hybrid(" + str(hybridNumber) + ")"))
                            except:
                                data = hist_to_list(detectorDirectory.Get("Board_0/" + opticalGroupName + "/" + hybrid + "/" +  "D_B(0)_O(" + str(opticalGroupNumber)+ ")_StripChannelNoise" + "Top" + "_Hybrid(" + str(hybridNumber) + ")"))
                        avg,rms,mm,MM = get_avg_rms(data)
                        side = side.lower()
                        hybrid_name = "right"
                        if int(hybridNumber) % 2 != 0:
                            hybrid_name = "left"
                        n_open  = sum([ x < open_thresh for x in data])
                        n_noisy = sum([ x > noisy_thresh for x in data])

                        for bin_number, value in enumerate(data):
                            noise_data.append([moduleName, positionNumber, hybrid_name, side, testTime, temperature, bin_number, value])

                        open_channels.append([moduleName, positionNumber, hybrid_name, side, testTime, temperature, n_open, n_noisy])
                        nn_open += n_open
                        nn_noisy += n_noisy

                inspec = int(nn_noisy <= nnoisy_thresh and nn_open <= nopen_thresh)
                moduleNameString = str(moduleName)
                spec_modules.append([moduleNameString, positionNumber, startTime, stopTime, temp, nn_open, nn_noisy, inspec])

                #ph2acf = detectorDirectory.Get("GitTag_Detector").GetName() #"v6-16"

                # Copy the ROOT file to the POTATO directory and rename accordingly
                #calibrationName = detectorDirectory.Get("CalibrationName_Detector").GetName()
                #tempLabel = f"+{temp}C" if int(temp) > 0 else f"{temp}C"
                #potato_file_name_convention = f"{moduleName}_{testTime}_{tempLabel}_{calibrationName}_{ph2acf}"
                #outputFileName = f"{outputFilesDir}_run" + runList[0] + f"/{potato_file_name_convention}.root"
                #outputFileNamesList.append(outputFileName)

                #outputFile = TFile.Open(outputFileName, "RECREATE")

                ## Create a new directory in the output file with the same name
                #outputDetectorDir = outputFile.mkdir("Detector")

                ## Recursively copy the directory contents
                #copyDirectory(detectorDirectory, outputDetectorDir, opticalGroupName)

                ## Write and close the output file
                #print("Writing file: ", outputFileName)
                #outputFile.Close()

        ROOT.gROOT.GetListOfFiles().Remove(inputTrackerFile)
        ROOT.gROOT.GetListOfFiles().Remove(inputTrackerMonitorFile)

    # Create a DataFrame from the data list
    df_noise = pd.DataFrame(noise_data, columns=['moduleName', 'position', 'hybrid_name', 'side', 'testTime', 'temperature', 'bin_number', 'value'])
    df_noise['testTime'] = pd.to_datetime(df_noise['testTime'], format='%Y-%m-%d_%Hh%Mm%Ss')
    # Sort the DataFrame by datetime
    df_noise = df_noise.sort_values(by='testTime')

    df_openchannels = pd.DataFrame(open_channels, columns=['moduleName', 'position', 'hybrid_name', 'side', 'testTime', 'temperature', 'n_open', 'n_noisy'])
    df_openchannels['testTime'] = pd.to_datetime(df_openchannels['testTime'], format='%Y-%m-%d_%Hh%Mm%Ss')
    # Sort the DataFrame by datetime
    df_openchannels = df_openchannels.sort_values(by='testTime')

    df_spec_modules = pd.DataFrame(spec_modules, columns=['moduleName', 'position', 'startTime', 'stopTime', 'temperature', 'nn_open', 'nn_noisy', 'inspec'])
    # Sort the DataFrame by datetime
    df_spec_modules = df_spec_modules.sort_values(by='startTime')

    # # Define the mean properties
    meanprops = {"marker": "x", "markerfacecolor": "red", "markeredgecolor": "red"}

    unique_modules = df_noise['moduleName'].unique()
    for module in unique_modules:
        print("----------------> Processing Module", module)
        module_data = df_noise[df_noise['moduleName'] == module]
        module_data_open = df_openchannels[df_openchannels['moduleName'] == module]

        # Create a boxplot grouped by temperature and differentiated by datetime
        plt.figure(figsize=(12, 8))
        sns.boxplot(x='testTime', y='value', hue='temperature', data=module_data, palette='Set2', showmeans=True, meanprops=meanprops, whis=[0.02, 99.98])
        plt.title(f'Noise distribution of module {module}', fontsize=16)
        plt.xlabel('Datetime of measurement', fontsize=16)
        plt.ylabel('Noise in $V_{cth}$', fontsize=16)
        plt.xticks(rotation=90, fontsize=12)
        plt.grid(True)
        plt.tight_layout()
        plt.savefig(os.path.join('./plots_run' + runString + '/', f'full_noise_by_datetime_{module}.pdf'))
        plt.close()

        # Create a plot of open channels grouped by temperature and differentiated by datetime
        plt.figure(figsize=(12, 8))
        for (hybrid_name, side), group in module_data_open.groupby(['hybrid_name', 'side']):
            label = f"{hybrid_name} - {side}"
            plt.plot(group['testTime'], group['n_open'], marker='o', label=label, linestyle='None')

        plt.xlabel('Datetime of measurement', fontsize=16)
        plt.ylabel('# Open channels', fontsize=16)
        plt.title(f'Open channels of module {module}', fontsize=16)
        plt.legend(title="Hybrid and Side", loc="best")
        plt.grid(True)
        plt.xticks(rotation=90, fontsize=12)
        plt.tight_layout()
        plt.savefig(os.path.join('./plots_run' + runString + '/', f'open_channel_by_datetime_{module}.pdf'))
        plt.close()

        # Create a plot of noisy channels grouped by temperature and differentiated by datetime
        plt.figure(figsize=(12, 8))
        for (hybrid_name, side), group in module_data_open.groupby(['hybrid_name', 'side']):
            label = f"{hybrid_name} - {side}"
            plt.plot(group['testTime'], group['n_noisy'], marker='o', label=label, linestyle='None')

        plt.xlabel('Datetime of measurement', fontsize=16)
        plt.ylabel('# Noisy channels', fontsize=16)
        plt.title(f'Noisy channels of module {module}', fontsize=16)
        plt.legend(title="Hybrid and Side", loc="best")
        plt.grid(True)
        plt.xticks(rotation=90, fontsize=12)
        plt.tight_layout()
        plt.savefig(os.path.join('./plots_run' + runString + '/', f'noisy_channel_by_datetime_{module}.pdf'))
        plt.close()

    #df_spec_modules['startTime'] = pd.to_datetime(df_spec_modules['startTime'])
    #df_result = df_spec_modules.groupby(["moduleName", "position"]).agg(
    #        testTime = ("testTime", "min"),
    #        max_open = ("nn_open", "max"),
    #        max_noisy = ("nn_noisy", "max"),

    #).reset_index()

    #df_result["inspec"] = df_result.apply(lambda row: 1 if row["max_open"] > 0 or row["max_noisy"] > 0 else 0, axis=1)
    #final_list = df_result[["moduleName", "position", "testTime", "inspec"]].values.tolist()

    final_list = df_spec_modules.values.tolist()
    return final_list
