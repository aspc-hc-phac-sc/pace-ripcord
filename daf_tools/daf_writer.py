# -*- coding: utf-8 -*-
"""
DAF Writer - v 0.3.0
--------------------
API for creating and editing Digital Assessment Forms (DAF).
"""

import codecs
import json
import logging
import re
import sys
from pathlib import Path
from typing import Dict, Any, List, Tuple

from bs4 import BeautifulSoup

if __name__== "__main__":
    from daf_parser import DAFParser
else:
    from .daf_parser import DAFParser

# Same logger family as PACE/RIPCORD, so it shares their console output when run inside RIPCORD
logger = logging.getLogger("pace_ripcord.daf_writer")


class DAFWriteError(Exception):
    """Custom exception for DAF writing errors."""
    pass


class DAFWriter:
    """
    Writer for Digital Assessment Form (DAF) HTML files.

    Provides methods to modify DAF content and add product assessments.
    """

    # special case - need to clean DAF
    ASSESSMENT_SPECIFIC_FIELDS = {
        'vaping', 'tobacco', 'brandname', 'manufacturer',
        'concentrations', 'volume', 'otherInfo', 'urlFound',
        'screenshotName'
    }

    def __init__(self, daf_html: BeautifulSoup):
        self.daf = daf_html
        self.parser = DAFParser(daf_html)

    @classmethod
    def from_file(cls, file_path: str) -> 'DAFWriter':
        """
        Create a DAFWriter instance from an HTML file.

        Args:
            file_path: Path to the HTML file

        Returns:
            DAFWriter instance

        Raises:
            FileNotFoundError: If the file doesn't exist
        """
        parser = DAFParser.from_file(file_path)
        return cls(parser.daf)

    def change_value(
        self,
        elem_id: str,
        value: str,
        elem_type: str = 'input'
    ) -> None:
        """
        Change a value in the DAF for both HTML element and saveData object.

        Args:
            elem_id: The element ID to modify
            value: The new value to set
            elem_type: The element type ('input', 'textarea', 'select',
                      'checkbox', 'radio')

        Raises:
            DAFWriteError: If the element cannot be found or updated
        """
        try:
            if elem_type == 'radio':
                self._update_radio_element(elem_id, value)
            elif elem_type == 'textarea':
                self._update_textarea_element(elem_id, value)
                return # textarea updates its own save data
            elif elem_type == 'select':
                self._update_select_element(elem_id, value)
            elif elem_type == 'checkbox':
                self._update_checkbox_element(elem_id, value)
            else:
                self._update_input_element(elem_id, value)

            self._update_save_data(elem_id, value)

        except Exception as e:
            raise DAFWriteError(
                f"Failed to change value for element '{elem_id}': {e}"
            )

    def _update_radio_element(self, elem_id: str, value: str) -> None:
        default_elem_id = f"{elem_id}notAssessed"
        try:
            default_element = self.parser.get_element_by_id(
                default_elem_id, 'radio'
            )
            if 'checked' in default_element.attrs:
                del default_element['checked']
        except Exception:
            pass

        target_elem_id = f"{elem_id}notCompliant"
        html_element = self.parser.get_element_by_id(target_elem_id, 'radio')
        html_element['checked'] = 'true'
        html_element['value'] = value

    def _update_textarea_element(self, elem_id: str, value: str) -> None:
        html_element = self.parser.get_element_by_id(elem_id, 'textarea')
        html_element['comments'] = value
        html_element.string = value

        # special case
        data_element = self.parser.get_element_by_id("saveData", "div")
        data_json = json.loads(data_element.text)

        if elem_id in data_json:
            if 'comments' in data_json[elem_id]:
                data_json[elem_id]['comments'] = value
            else:
                data_json[elem_id]['value'] = value

            data_element.string = json.dumps(data_json)

    def _update_select_element(self, elem_id: str, value: str) -> None:
        html_element = self.parser.get_element_by_id(elem_id, 'select')
        html_element['value'] = value

        for option in html_element.find_all('option'):
            if option.get('value') == value:
                option['selected'] = 'selected'
            elif 'selected' in option.attrs:
                del option['selected']

    def _update_checkbox_element(self, elem_id: str, value: str) -> None:
        html_element = self.parser.get_element_by_id(elem_id, 'checkbox')
        html_element['value'] = value

        if value.lower() == 'true':
            html_element['checked'] = 'true'
        elif 'checked' in html_element.attrs:
            del html_element['checked']

    def _update_input_element(self, elem_id: str, value: str) -> None:
        html_element = self.parser.get_element_by_id(elem_id, 'input')
        html_element['value'] = value

    def _update_save_data(self, elem_id: str, value: str) -> None:
        data_element = self.parser.get_element_by_id('saveData', 'div')
        data_json = json.loads(data_element.text)

        if elem_id not in data_json:
            raise DAFWriteError(
                f"Element '{elem_id}' not found in saveData object"
            )

        data_json[elem_id]['value'] = value
        data_element.string = json.dumps(data_json)

    def add_assessment(
        self,
        assessment: Dict[str, Tuple[str, str]],
        assessment_template: str = 'ONLINE_2026',
        location: str = 'addAssessment'
    ) -> int:
        """
        Add a new product assessment to the DAF.

        Args:
            assessment: Dictionary mapping field names to (value, type) tuples
                       Example: {'brandname': ('Test Brand', 'input')}
            assessment_template: Template name from assessments.json
            location: ID of the button element where assessment is inserted

        Returns:
            Index of the newly added assessment

        Raises:
            DAFWriteError: If assessment cannot be added
        """
        try:
            index = self.parser.get_assessment_count('assessments')
            #index = self.parser.get_assessment_count('p4AssessmentContainer')

            template_data = self._load_assessment_template(assessment_template)
            html_template = template_data['html_string']
            save_data_template = template_data['saveData']

            html_updated = self._replace_template_index(html_template, index)
            soup = BeautifulSoup(html_updated, 'html.parser')

            button = self.parser.get_element_by_id(location, 'button')
            button.insert_before(soup)

            self._update_save_data_for_assessment(
                index, save_data_template
            )

            self._populate_assessment_values(index, assessment)

            return index

        except Exception as e:
            raise DAFWriteError(f"Failed to add assessment: {e}")

    @staticmethod
    def _load_assessment_template(template_name: str) -> Dict[str, Any]:
        """
        Load an assessment template from assessments.json.

        Args:
            template_name: Name of the template to load

        Returns:
            Dictionary containing 'html_string' and 'saveData'

        Raises:
            FileNotFoundError: If assessments.json is not found
            KeyError: If template name doesn't exist
        """

        file_path = Path(__file__).parent / 'assessments.json'

        if file_path is None:
            raise FileNotFoundError(
                "assessments.json not found in expected locations"
            )

        with codecs.open(file_path, 'r', 'utf-8') as f:
            templates = json.load(f)

        if template_name not in templates:
            raise KeyError(
                f"Template '{template_name}' not found in assessments.json"
            )

        return templates[template_name]

    @staticmethod
    def _replace_template_index(template: str, index: int) -> str:
        """
        Replace template placeholder $0_ with actual index.

        Args:
            template: Template string with $0_ placeholders
            index: Index to replace with

        Returns:
            Updated template string
        """
        return re.sub(r'\$0_', f'${index}_', template)

    def _update_save_data_for_assessment(
        self,
        index: int,
        save_data_template: Dict[str, Any]
    ) -> None:
        """
        Update the saveData object with new assessment data.

        Args:
            index: Assessment index
            save_data_template: Template saveData to add
        """
        save_data_str = json.dumps(save_data_template)
        save_data_str = self._replace_template_index(save_data_str, index)
        save_data = json.loads(save_data_str)

        data_element = self.parser.get_element_by_id('saveData', 'div')
        data_json = json.loads(data_element.text)

        save_data[f"${index}_assessmentHeading"]['count'] = index + 1

        container_elements = data_json['assessments']['elements'].copy()

        data_json['assessments']['elements'] = container_elements[:-1]
        data_json['assessments']['elements'].append(
            f'${index}_assessment'
        )
        data_json['assessments']['elements'].append(
            container_elements[-1]
        )

        data_json.update(save_data)
        data_element.string = json.dumps(data_json)

    def _populate_assessment_values(
        self,
        index: int,
        assessment: Dict[str, Tuple[str, str]]
    ) -> None:
        """
        Populate the newly added assessment with values.

        Args:
            index: Assessment index
            assessment: Dictionary mapping field names to (value, type) tuples
        """
        prefix = f'${index}_'

        for key, (value, elem_type) in assessment.items():
            try:
                if key in self.ASSESSMENT_SPECIFIC_FIELDS:
                    # Fields that include '_assessment_' in their ID need to clean DAF
                    elem_id = f'${index}_assessment_{key}'
                elif key == 'NCs':
                    self._handle_non_compliance(index, value)
                    continue
                else:
                    elem_id = prefix + key

                self.change_value(elem_id, value, elem_type)

            except Exception as e:
                logger.warning(f"Warning: Failed to set field '{key}': {e}")

    def _handle_non_compliance(self, index: int, nc_list: List[str]) -> None:
        """
        Handle non-compliance (NC) fields specially.

        Args:
            index: Assessment index
            nc_list: List of non-compliance codes
        """
        for nc_code in nc_list:
            elem_id = f'${index}_{nc_code.lower()}'
            try:
                self.change_value(elem_id, 'notCompliant', 'radio')
            except Exception as e:
                logger.warning(f"Warning: Failed to set NC field '{nc_code}': {e}")

    def save(self, output_path: str) -> None:
        """
        Save the modified DAF to a file.

        Args:
            output_path: Path where the file should be saved

        Raises:
            IOError: If file cannot be written
        """
        try:
            with codecs.open(output_path, 'w', 'utf-8') as f:
                f.write(str(self.daf))
        except Exception as e:
            raise IOError(f"Failed to save DAF to '{output_path}': {e}")


def main():
    """Main function for testing the DAF writer."""
    assessment_1 = {
        "assessmentScreenshotName": ("screenshot_1", "input"),
        "assessmentType": ("vapingAssessment", "select"),
        "assessmentBrandName": ("manufacturer_1", "input"), # these are mixed up in DAF
        "assessmentFlavour": ("brandName_1", "input"), # these are mixed up in DAF
        "assessmentProductInfo": ("concentrations_1" + "mg/mL;" + "volumes_1" + "mL", "input"),
        "assessmentOtherInfo": ("otherInfo_1", "input"),
        "assessmentURL": ("urlFound_1", "input"),
        "vapingNonCompliance": ("tvpa 30.21(1)", "select"),
        "whereLabel": ("checked", "checkbox"),
        "whereImage": ("", "checkbox"),
        "whereDescription": ("checked", "checkbox"),
        "whereOther": ("", "checkbox"),
        "assessmentComments": ("tvpa 30.21(1)_comment_1", "input"),
    }
    assessment_2 = {
        "assessmentScreenshotName": ("screenshot_2", "input"),
        "assessmentType": ("vapingAssessment", "select"),
        "assessmentBrandName": ("manufacturer_2", "input"), # these are mixed up in DAF
        "assessmentFlavour": ("brandName_2", "input"), # these are mixed up in DAF
        "assessmentProductInfo": ("concentrations_2" + "mg/mL;" + "volumes_2" + "mL", "input"),
        "assessmentOtherInfo": ("otherInfo_2", "input"),
        "assessmentURL": ("urlFound_2", "input"),
        "vapingNonCompliance": ("tvpa 30.1-1", "select"),
        "whereLabel": ("", "checkbox"),
        "whereImage": ("checked", "checkbox"),
        "whereDescription": ("", "checkbox"),
        "whereOther": ("checked", "checkbox"),
        "assessmentComments": ("tvpa 30.1-1_comment_2", "input"),
    }
    #assessment_1 = {
    #    'vaping': ('true', 'checkbox'),
    #    'tobacco': ('', 'checkbox'),
    #    'p4_representationVP': ('true', 'checkbox'),
    #    'p4_representationTP': ('', 'checkbox'),
    #    'brandname': ('Test Brand 1', 'input'),
    #    'manufacturer': ('Test Man 1', 'input'),
    #    'concentrations': ('20 mg/mL', 'input'),
    #    'volume': ('30 mL', 'input'),
    #    'otherInfo': ('', 'input'),
    #    'urlFound': ('www.example.com/prod1', 'input'),
    #    'screenshotName': ('screenshot1', 'input'),
    #    'NCs': (['TVPA 30.48(1)'], 'radio'),
    #    'tvpa 30.48(1)': ("ALLO' GOVNA'", 'textarea'),
    #}
    #
    #assessment_2 = {
    #    'vaping': ('true', 'checkbox'),
    #    'tobacco': ('', 'checkbox'),
    #    'p4_representationVP': ('true', 'checkbox'),
    #    'p4_representationTP': ('', 'checkbox'),
    #    'brandname': ('Test Brand 2', 'input'),
    #    'manufacturer': ('Test Man 2', 'input'),
    #    'concentrations': ('10 mg/mL', 'input'),
    #    'volume': ('60 mL', 'input'),
    #    'otherInfo': ('', 'input'),
    #    'urlFound': ('www.example.com/prod2', 'input'),
    #    'screenshotName': ('screenshot2', 'input'),
    #    'NCs': (['TVPA 30.1', 'TVPA 30.21(1)'], 'radio')
    #}

    try:
        writer = DAFWriter.from_file('DAF_TEMPLATE.html')
        writer.change_value("attestationCheckbox", "true")

        logger.info("Adding assessment 1...")
        writer.add_assessment(assessment_1)

        logger.info("Adding assessment 2...")
        writer.add_assessment(assessment_2)

        logger.info("Saving to test_output.html...")
        writer.save('test_output.html')

        logger.info("Successfully created test_output.html")

    except Exception as e:
        logger.error(f"Error: {e}")
        raise


if __name__ == '__main__':
    # Standalone test run: print messages to the console as before
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    main()
