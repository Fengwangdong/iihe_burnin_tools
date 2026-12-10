from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
import sys
import subprocess
from plotBurnInOutput import *
from plotIV import *
import json
import time
from xml_parameter_reader import read_xml_parameters
from pathlib import Path
import requests

app = QApplication(sys.argv)
auto_widget_dic = {}

webhook = "https://mattermost.web.cern.ch/hooks/5duufkqidtdxbjswefb9xp8fzh"
def send_mattermost(message):

    payload = {
        "text": message
    }

    try:
        requests.post(
            webhook,
            json=payload,
            timeout=10
        )
        print("Mattermost message sent.")

    except Exception as e:
        print(e)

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

def input_field_creator(label_text, input_default = None, input_unique_name = None):
    the_group  = QGroupBox()
    the_layout = QHBoxLayout(the_group)
    the_layout.addWidget(label_creator(label_text, 600*0.94*0.3),0)
    the_layout.addWidget(input_creator(input_default, 600*0.94*(1-0.3),input_unique_name),1)

    return the_group

def button_creator(name, action, set_width = -1, unique_name = None):
    button = QPushButton(name)
    button.clicked.connect(action)
    if set_width > 0:
        button.setFixedWidth( int(set_width) )
    if unique_name:
        auto_widget_dic[unique_name] = button
    return button

def label_creator(name,set_width = -1, unique_name = None):
    label = QLabel(name)
    if set_width > 0:
        label.setFixedWidth( int(set_width) )
    if unique_name:
        auto_widget_dic[unique_name] = label
    return label

def input_creator(default = None, set_width = -1, unique_name = None):
    if default:
        vb = QLineEdit(f"{default}")
    else:
        vb = QLineEdit("")

    if set_width > 0:
        vb.setFixedWidth( int(set_width) )
    if unique_name:
        auto_widget_dic[unique_name] = vb

    return vb

def get_current_run():
    file_path = "/home/BI2/otsdaq-cms-burninbox-data_20260902/Brussels/UserData/ServiceData/RunNumber/CalibrationRunsNextRunNumber.txt"
    with open(file_path, "r") as f:
        run_number = int(f.read().strip()) - 1
    return run_number

class MainWindow(QMainWindow):
    def __init__(self):
        super(MainWindow, self).__init__()
        self.app = QApplication(sys.argv)
        self.dir_loaded = None

        self.window = QWidget()
        self.window.setGeometry(0, 0, 800, 800)
        self.window.setWindowTitle("Burn-in analyzer & uploader")

        self.alert_message = ""
        self.report_message = "Burn-in batch result: \n"
        self.run = get_current_run()

        main_box_group = QGroupBox(self.window)
        main_box_widgets = QVBoxLayout(main_box_group)

        main_box_widgets.addWidget(input_field_creator("Operator","Unknown","operator_field"))
        main_box_widgets.addWidget(input_field_creator("Bias","600","bias_field"))
        main_box_widgets.addWidget(input_field_creator("Run#",self.run,"run_field"))

        main_box_widgets.addWidget(label_creator("User comment:"))
        self.user_comment = QTextEdit()
        self.user_comment.setPlaceholderText("Add any comment on the measurement here...")

        main_box_widgets.addWidget(self.user_comment)
        main_box_widgets.addWidget(button_creator("Run and upload Burn-in analysis", self.upload, unique_name="upload_button"))

        self.window.show()
        self.app.exec()

    def analyzeNoiseAndIVMeasurement(self):
        self.bias = 0
        try:
            self.bias = float(auto_widget_dic["bias_field"].text())
        except:
            self.alert(f"Unable to convert bias {auto_widget_dic['bias_field'].text()} to float... Please type a correct number!")
            return 0

        print("bias voltage is:", self.bias)
        #outputFileName = subprocess.check_output("ls -t TrackerHistos/TrackerHistos_*.root | head -n 1", shell=True, text=True).strip()
        #prefix = outputFileName.find("_") + 1
        #suffix = outputFileName.find(".root")
        #self.run = outputFileName[prefix:suffix]
        
        self.run = auto_widget_dic["run_field"].text()
        print("The current run number is:", self.run)
        
        #mkdirCommand = "mkdir ./OutputFiles_run" + self.run
        #os.system(mkdirCommand)
        #self.analysis_result = produceFullNoiseMeasurement(self.run, self.bias)
        #print(self.analysis_result)
        #self.iv_result = produceIVCurveMeasurement(self.run, self.bias)
        #print(self.iv_result)

        try:
            self.analysis_result = produceFullNoiseMeasurement(self.run, self.bias)
            print(self.analysis_result)
        except:
            self.analysis_result = []
            self.alert("ERROR: Invalid readout input!")

        try:
            self.iv_result = produceIVCurveMeasurement(self.run, self.bias)
            print(self.iv_result)
        except:
            self.iv_result = []
            self.alert("ERROR: Invalid IV input!")

        #self.alert("Analysis completed! Please click the upload button:)")

    def generate_test_info(self):
        self.analyzeNoiseAndIVMeasurement()

        start_times = []
        stop_times = []
        temperatures = []
        bias_HV = []
        opens = []
        noisys = []
        in_specs = []

        header_data = []
        data_dic = []

        operatorName = auto_widget_dic["operator_field"].text()

        self.moduleList = []
        self.in_specs_global = []
        for item in self.analysis_result:
            if item[0] not in self.moduleList:
               self.moduleList.append(item[0])
               self.in_specs_global.append(1)
               header_data.append(
                       {'part_key': item[0],
                        'test_type_id': 7,
                        'test_station_key': 'Burn-In',
                        'operator': operatorName,
                        'in_spec': item[7],
                        'measured_at': timestamp_to_str(item[2]),
                       }
               )

               data_dic.append(
                       {#'started_at' : timestamp_to_str(item[2]),
                        'position_index': item[1],
                       }
               )

               start_times.append([])
               stop_times.append([])
               temperatures.append([])
               bias_HV.append([])
               opens.append([])
               noisys.append([])
               in_specs.append([])

        for i,item in enumerate(self.moduleList):
            for column in self.analysis_result:
                if column[0] == item:
                   start_times[i].append(timestamp_to_str(column[2]))
                   stop_times[i].append(timestamp_to_str(column[3]))
                   temperatures[i].append(column[4])
                   bias_HV[i].append(self.bias)
                   opens[i].append(column[5])
                   noisys[i].append(column[6])
                   in_specs[i].append(column[7])
                   self.in_specs_global[i] = (self.in_specs_global[i] and column[7])

        for i,item in enumerate(self.moduleList):
            for column in self.analysis_result:
                if column[0] == item:
                    #data_dic[i]['stopped_at'] = stop_times[i][len(stop_times[i])-1]
                    data_dic[i]['comments'] = self.user_comment.toPlainText()
                    data_dic[i]['measurement'] = json.dumps({
                       'start_times' : start_times[i],
                       'stop_times' : stop_times[i],
                       'temperatures' : temperatures[i],
                       'bias' : bias_HV[i],
                       'opens' : opens[i],
                       'noisys' : noisys[i],
                       'in_specs': in_specs[i],
                   })

        for i,item in enumerate(self.moduleList):
            header_data[i]['in_spec'] = self.in_specs_global[i]
            if self.in_specs_global[i] == 0:
                self.alert_message += ("WARN: " + item + " showed bad channels!" + "\n")
                self.report_message += (":x: " + item + " showed bad channels in Burn-in!" + "\n")
            else:
                self.report_message += (":white_check_mark: " + item + " readout GOOD in Burn-in!" + "\n")

        self.header_data = header_data
        self.data_dic = data_dic

        #if len(alert_message):
        #    self.alert(alert_message)
        return 1

    def generate_iv_info(self):
        temperatures = []
        temperatures_2 = []
        humidity = []
        bias_HV = []
        current_HV = []
        in_specs = []
        testTime = []

        iv_data = []
        iv_sub_data = []

        operatorName = auto_widget_dic["operator_field"].text()

        self.moduleList = []
        self.dateTimeList = []
        self.temperatureList = []

        for item in self.iv_result:
            if item[1] not in self.dateTimeList:
               self.dateTimeList.append(item[1])
               self.temperatureList.append(item[2])
               iv_data.append([])
               iv_sub_data.append([])

               temperatures.append([])
               temperatures_2.append([])
               bias_HV.append([])
               current_HV.append([])
               humidity.append([])
               in_specs.append([])
               testTime.append([])

        for item in self.iv_result:
            if item[0] not in self.moduleList:
               self.moduleList.append(item[0])

               for idateTime in range(len(self.dateTimeList)):
                   iv_data[idateTime].append(
                           {'part_key': item[0],
                            'test_type_id': 1,
                            'test_station_key': 'Burn-In',
                            'operator': operatorName,
                           }
                   )

                   iv_sub_data[idateTime].append(
                           {
                            'construction_step': "Burn-In",
                           }
                   )

                   temperatures[idateTime].append([])
                   temperatures_2[idateTime].append([])
                   bias_HV[idateTime].append([])
                   current_HV[idateTime].append([])
                   humidity[idateTime].append([])
                   in_specs[idateTime].append([])
                   testTime[idateTime].append([])

        for idateTime in range(len(self.dateTimeList)):
            for i,item in enumerate(self.moduleList):
                for column in self.iv_result:
                    if column[0] == item and column[1] == self.dateTimeList[idateTime]:
                       temperatures[idateTime][i].append(column[2])
                       bias_HV[idateTime][i].append(column[3]*(-1))
                       current_HV[idateTime][i].append(column[4])
                       humidity[idateTime][i].append(0)
                       temperatures_2[idateTime][i].append(None)
                       in_specs[idateTime][i] = column[5]
                       testTime[idateTime][i] = timestamp_to_str(column[1])

        for idateTime in range(len(self.dateTimeList)):
            for i,item in enumerate(self.moduleList):
                iv_data[idateTime][i]['in_spec'] = in_specs[idateTime][i]
                iv_data[idateTime][i]['measured_at'] = testTime[idateTime][i]

                for column in self.iv_result:
                    if column[0] == item and column[1] == self.dateTimeList[idateTime]:
                       iv_sub_data[idateTime][i]['comments'] = self.user_comment.toPlainText()
                       iv_sub_data[idateTime][i]['measurement'] = json.dumps({
                           'Bias [V]' : bias_HV[idateTime][i],
                           'Current [nA]' : current_HV[idateTime][i],
                           'TEMP1 [C]' : temperatures[idateTime][i],
                           'TEMP2 [C]' : temperatures_2[idateTime][i],
                           'HUMI [%]' : humidity[idateTime][i],
                       })

        self.iv_data = iv_data
        self.iv_sub_data = iv_sub_data

        for idateTime in range(len(self.dateTimeList)):
            for i,item in enumerate(self.moduleList):
                if in_specs[idateTime][i] == 0:
                   self.alert_message += ("WARNING: IV curve of " + item + " at " + str(self.temperatureList[idateTime]) + " [C] out of specs!" + "\n")
                   self.report_message += (":x: " + item + ": IV curve is out of specs at " + str(self.temperatureList[idateTime]) + " [C]! \n")
                else:
                   self.report_message += (":white_check_mark: " + item + ": GOOD IV at " + str(self.temperatureList[idateTime]) + " [C]! \n")

        #if len(alert_message):
        #    self.alert(alert_message)
        return 1


    def upload(self):
        auto_widget_dic["upload_button"].setDisabled(True)
        what_was_done = []
        if not self.potato_summary():
            self.alert("Unable to complete POTATO summary...")
            auto_widget_dic["upload_button"].setDisabled(False)
            return 0

        if not self.generate_test_info():
            self.alert("Unable to generate readout info...")
            auto_widget_dic["upload_button"].setDisabled(False)
            return 0

        if not self.upload_readout():
            self.alert("Unable to upload readout info...")
            auto_widget_dic["upload_button"].setDisabled(False)
            return 0

        if not self.generate_iv_info():
            self.alert("Unable to generate IV info...")
            auto_widget_dic["upload_button"].setDisabled(False)
            return 0

        if not self.upload_iv():
            self.alert("Unable to upload IV info...")
            auto_widget_dic["upload_button"].setDisabled(False)
            return 0

        what_was_done.append("Everything has been uploaded successfully!\n")
        #self.alert_message += "Nothing was done, exiting..."

        if len(what_was_done) != 0:
            self.alert_message += "\n".join(what_was_done)

        self.alert(self.alert_message)
        send_mattermost(self.report_message)
        self.window.close()

    def alert(self,txt):
        msgBox=QMessageBox()
        msgBox.setText(txt)
        msgBox.exec()

    def upload_readout(self):
        try:
            file_dir = os.path.dirname(os.path.abspath(__file__))
            #sys.path.append(os.path.join(file_dir, '..'))
            #sys.path.append(os.path.join(file_dir, '../gabrielClient'))
            sys.path.append(os.path.join(file_dir, 'gabrielClient'))

            from GabrielClient import GabrielClient
            client = GabrielClient(verbose=2)
            client.login()

            for iModule, moduleName in enumerate(self.moduleList):
                print("Readout to be uploaded:", moduleName)
                #zipCommand = "zip -r OutputFiles_" + str(moduleName) + "_run" + self.run + ".zip OutputFiles_run" + self.run + "/" + str(moduleName) + "*.root"
                zipCommand = "zip -r OutputFiles_" + str(moduleName) + "_run" + self.run + ".zip /home/BI2/potato/data/LocalFiles/Analyzer/" + str(moduleName) + "*.xml " + "/home/BI2/potato/data/LocalFiles/Grader/" + str(moduleName) + "*.xml " + "/home/BI2/potato/data/LocalFiles/TestOutput/" + str(moduleName) + "*.root" 
                os.system(zipCommand)

                data = self.header_data[iModule]
                sub_data = self.data_dic[iModule]
                print(data)
                print(sub_data)
                files = [
                            ('upload_files[]', open('plots_run' + self.run + '/full_noise_by_datetime_' + str(moduleName) + '.pdf','rb')),
                            ('upload_files[]', open('plots_run' + self.run + '/noisy_channel_by_datetime_' + str(moduleName) + '.pdf','rb')),
                            ('upload_files[]', open('plots_run' + self.run + '/open_channel_by_datetime_' + str(moduleName) + '.pdf','rb')),
                            ('upload_files[]', open('OutputFiles_' + str(moduleName) + "_run" + self.run + '.zip','rb')),
                        ]
                client.create_test(test_data=data, sub_type_data=sub_data, files_=files)
                time.sleep(6)
                print("Wait until 6 seconds ...")

        #finally:
            client.close()

        except Exception as e:
            self.alert("Error in uploading module readout tests to Gabriel ...")
            print(e)
            return 0

        #self.alert("Upload module readout successful!")
        os.system("rm -rf OutputFiles_*.zip")
        os.system("rm -rf /home/BI2/potato/data/LocalFiles/*.xml")
        os.system("rm -rf /home/BI2/potato/data/LocalFiles/Analyzer/*.xml")
        os.system("rm -rf /home/BI2/potato/data/LocalFiles/Grader/*.xml")
        os.system("rm -rf /home/BI2/potato/data/LocalFiles/TestOutput/*.root")
        os.system("rm -rf /home/BI2/potato/data/LocalFiles/DropBox/*.root")
        return 1


    def upload_iv(self):
        try:
            file_dir = os.path.dirname(os.path.abspath(__file__))
            #sys.path.append(os.path.join(file_dir, '..'))
            #sys.path.append(os.path.join(file_dir, '../gabrielClient'))
            sys.path.append(os.path.join(file_dir, 'gabrielClient'))

            from GabrielClient import GabrielClient
            client = GabrielClient(verbose=2)
            client.login()

            for itemp in range(len(self.temperatureList)):
                for iModule, moduleName in enumerate(self.moduleList):
                    print("IV Curve to be uploaded:", moduleName)

                    data = self.iv_data[itemp][iModule]
                    sub_data = self.iv_sub_data[itemp][iModule]
                    print(data)
                    print(sub_data)
                    client.create_test(test_data=data, sub_type_data=sub_data)
                    time.sleep(10)
                    print("Wait until 10 seconds ...")

        #finally:
            client.close()

        except Exception as e:
            self.alert(
                "Gabriel: Readout upload succeeded, but IV upload failed. "
                "Please check Gabriel before intervention."
            )
            print(e)
            return 0

        #self.alert("Upload module IV Curve successful!")
        return 1

    def potato_converter(self):
        command = (
        "cd /home/BI2/potatoconverters && "
        "source setup.sh && "
        f"python SplitBurninTrackerFile.py -r {self.run} -i"
        )

        try:
            print(f"Executing: {command}")
            subprocess.run(
                command,
                shell=True,
                executable="/bin/bash",
                check=True
            )
            return 1

        except subprocess.CalledProcessError as e:
            print(f"POTATO converter failed: {e}")
            self.alert(
                "Could not convert Burn-in Run output files "
                "into POTATO format."
            )
            return 0

    def potato_express(self):
        command = (
        "cd /home/BI2/potato && "
        "source setupPotato.sh && "
        "cd Express && "
        "./PotatoExpress -u cmsbetrk -p G5H8t8uaU7Wwsb0 --upload"
        )

        try:
            subprocess.run(
                command,
                shell=True,
                executable="/bin/bash",
                check=True
            )

        except:
            xml_directory = Path("/home/BI2/potato/data/LocalFiles/")

            grader_directory = xml_directory / "Grader"
            grader_directory.mkdir(parents=True, exist_ok=True)

            xml_files = list(xml_directory.glob("Grader*.xml"))

            if not xml_files:
                self.alert(
                    "Potato Express completed, but no Grader*.xml files "
                    f"were found in:\n{xml_directory}"
                )
                return 0

            moved_files = []

            for xml_file in xml_files:
                filename = xml_file.name

                # Only remove the prefix if it is exactly at the beginning.
                if not filename.startswith("Grader"):
                    continue

                new_filename = filename[len("Grader"):]
                destination = grader_directory / new_filename

                xml_file.rename(destination)
                moved_files.append(destination.name)

            return 1

        #except subprocess.CalledProcessError as e:
        #    print(f"PotatoExpress failed: {e}")
        #    self.alert(
        #        "Could not upload POTATO data.\n"
        #        f"{e}"
        #    )
        #    return 0
            

    def potato_summary(self):
        #if not self.potato_converter():
        #    return 0

        #if not self.potato_express():
        #    return 0

    # Read XML files only after both operations succeeded

        xml_directory = Path("/home/BI2/potato/data/LocalFiles/Grader/") #POTATO grade file path

        for xml_file in xml_directory.glob("*.xml"):

            params = read_xml_parameters(xml_file)

            print("\nFile:", xml_file.name)
            print("Module:", params["module_name"])
            print("Temperature:", params["temperature"])
            print("Test type:", params["test_type"])
            print("Test result:", params["test_result"])
            print("Overall grade:", params["overall_grade"])

            if params["overall_grade"] == "A":
                self.report_message += f":white_check_mark: {params['module_name']} ({params['test_type']}) in {params['temperature']}: Grade is {params['overall_grade']} (Type: {params['test_result']})\n"
            else:
                self.report_message += f":warning: {params['module_name']} ({params['test_type']}) in {params['temperature']}: Grade is {params['overall_grade']} (Type: {params['test_result']})\n"
        
        return 1
############################################################################################
if __name__ == "__main__":
    MainWindow()
