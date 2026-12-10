import xml.etree.ElementTree as ET
import re
from pathlib import Path


def read_xml_parameters(xml_file):
    """
    Read important parameters from one XML file.

    Parameters
    ----------
    xml_file : str or Path
        Path to the XML file.

    Returns
    -------
    dict
        Extracted parameters.
    """

    # Read XML
    tree = ET.parse(xml_file)
    root = tree.getroot()

    # Helper function to get text from an XML tag
    def get_part(tag_name):
        # Find the DATA element inside DATA_SET
        element = root.find(f"./DATA_SET/PART/{tag_name}")

        if element is None or element.text is None:
            return None

        return element.text.strip()

    def get_text(tag_name):
        # Find the DATA element inside DATA_SET
        element = root.find(f"./DATA_SET/DATA/{tag_name}")

        if element is None or element.text is None:
            return None

        return element.text.strip()

    # Extract module name
    module_name = get_part("NAME_LABEL")

    # Extract ROOT_FILE
    root_file = get_text("ROOT_FILE")

    # Extract temperature and test type from ROOT_FILE
    temperature = None
    test_type = None

    if root_file is not None:

        # Example:
        # ..._+19C_2SquickTest_v6-32.root
        # ..._-32C_2SfullTest_v6-32.root

        filename_pattern = (
            r"_([+-]\d+C)_(2S(?:quickTest|fullTest))_"
        )

        match = re.search(filename_pattern, root_file)

        if match:
            temperature = match.group(1)
            test_type = match.group(2)

    # Extract TYPE and OVERALL
    test_result = get_text("TYPE")
    overall_grade = get_text("OVERALL")

    # Return all parameters in a dictionary
    return {
        "module_name": module_name,
        "temperature": temperature,
        "test_type": test_type,
        "test_result": test_result,
        "overall_grade": overall_grade,
    }
