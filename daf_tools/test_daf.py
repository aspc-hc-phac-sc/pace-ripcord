"""
Unit tests for DAF Parser and Writer modules.

Run with: python -m pytest test_daf.py
Or: python test_daf.py
"""

import unittest
import tempfile
import json
from pathlib import Path
from bs4 import BeautifulSoup

from daf_parser import DAFParser, DAFParseError
from daf_writer import DAFWriter, DAFWriteError


class TestDAFParser(unittest.TestCase):
    """Test cases for DAFParser class."""
    
    def setUp(self):
        """Create a minimal test HTML structure."""
        self.test_html = """
        <html>
            <head><title>Test DAF Form</title></head>
            <body>
                <input id="inspector" value="John Doe" />
                <input id="testField" value="test value" />
                <select id="testSelect">
                    <option value="opt1">Option 1</option>
                    <option value="opt2" selected="selected">Option 2</option>
                </select>
                <input type="checkbox" id="testCheckbox" checked="true" />
                <textarea id="testTextarea">Test content</textarea>
                <div id="p4AssessmentContainer">
                    <div id="$0_assessment">Assessment 0</div>
                    <div id="$1_assessment">Assessment 1</div>
                    <div id="$2_assessment">Assessment 2</div>
                    <div id="other_div">Other</div>
                </div>
                <div id="saveData">{}</div>
            </body>
        </html>
        """
        self.soup = BeautifulSoup(self.test_html, 'html.parser')
        self.parser = DAFParser(self.soup)
    
    def test_get_title(self):
        """Test retrieving the document title."""
        title = self.parser.get_title()
        self.assertIsNotNone(title)
        self.assertEqual(title.string, "Test DAF Form")
    
    def test_get_element_by_id_success(self):
        """Test successfully retrieving an element by ID."""
        element = self.parser.get_element_by_id('testField')
        self.assertEqual(element.get('value'), 'test value')
    
    def test_get_element_by_id_not_found(self):
        """Test error when element ID doesn't exist."""
        with self.assertRaises(DAFParseError) as context:
            self.parser.get_element_by_id('nonexistent_id')
        
        self.assertIn('not found', str(context.exception))
    
    def test_get_element_by_id_checkbox(self):
        """Test retrieving checkbox element."""
        element = self.parser.get_element_by_id('testCheckbox', 'checkbox')
        self.assertIsNotNone(element)
        self.assertIn('checked', element.attrs)
    
    def test_get_assessment_count(self):
        """Test counting assessments in container."""
        count = self.parser.get_assessment_count('p4AssessmentContainer')
        self.assertEqual(count, 3)
    
    def test_has_id_true(self):
        """Test has_id returns True for element with ID."""
        element = self.soup.find('input', {'id': 'inspector'})
        self.assertTrue(DAFParser._has_id(element))
    
    def test_has_id_false(self):
        """Test has_id returns False for element without ID."""
        element = self.soup.new_tag('div')
        self.assertFalse(DAFParser._has_id(element))
    
    def test_from_file_not_found(self):
        """Test error when file doesn't exist."""
        with self.assertRaises(FileNotFoundError):
            DAFParser.from_file('nonexistent_file.html')
    
    def test_from_file_success(self):
        """Test successful file loading."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False) as f:
            f.write(self.test_html)
            temp_path = f.name
        
        try:
            parser = DAFParser.from_file(temp_path)
            self.assertIsInstance(parser, DAFParser)
            self.assertIsNotNone(parser.get_title())
        finally:
            Path(temp_path).unlink(missing_ok=True)


class TestDAFWriter(unittest.TestCase):
    """Test cases for DAFWriter class."""
    
    def setUp(self):
        """Create a minimal test HTML structure with saveData."""
        self.test_html = """
        <html>
            <body>
                <input id="testField" value="initial" />
                <input type="checkbox" id="testCheckbox" />
                <select id="testSelect">
                    <option value="opt1">Option 1</option>
                    <option value="opt2">Option 2</option>
                </select>
                <textarea id="testTextarea"></textarea>
                <div id="p4AssessmentContainer">
                    <button id="addP4Assessment">Add Assessment</button>
                </div>
                <div id="saveData">{
                    "testField": {"name": "testField", "type": "input", "value": "initial"},
                    "testCheckbox": {"name": "testCheckbox", "type": "checkbox", "value": false},
                    "testSelect": {"name": "testSelect", "type": "select", "value": "opt1"},
                    "testTextarea": {"name": "testTextarea", "type": "textarea", "value": ""},
                    "p4AssessmentContainer": {
                        "name": "p4AssessmentContainer",
                        "elements": ["addP4Assessment"]
                    }
                }</div>
            </body>
        </html>
        """
        self.soup = BeautifulSoup(self.test_html, 'html.parser')
        self.writer = DAFWriter(self.soup)
    
    def test_change_value_input(self):
        """Test changing a regular input value."""
        self.writer.change_value('testField', 'new value', 'input')
        
        # Check HTML was updated
        element = self.writer.parser.get_element_by_id('testField')
        self.assertEqual(element.get('value'), 'new value')
        
        # Check saveData was updated
        save_data = self._get_save_data()
        self.assertEqual(save_data['testField']['value'], 'new value')
    
    def test_change_value_checkbox_true(self):
        """Test checking a checkbox."""
        self.writer.change_value('testCheckbox', 'true', 'checkbox')
        
        element = self.writer.parser.get_element_by_id('testCheckbox', 'checkbox')
        self.assertIn('checked', element.attrs)
    
    def test_change_value_checkbox_false(self):
        """Test unchecking a checkbox."""
        # First check it
        self.writer.change_value('testCheckbox', 'true', 'checkbox')
        # Then uncheck it
        self.writer.change_value('testCheckbox', 'false', 'checkbox')
        
        element = self.writer.parser.get_element_by_id('testCheckbox', 'checkbox')
        self.assertNotIn('checked', element.attrs)
    
    def test_change_value_select(self):
        """Test changing a select dropdown value."""
        self.writer.change_value('testSelect', 'opt2', 'select')
        
        element = self.writer.parser.get_element_by_id('testSelect', 'select')
        options = element.find_all('option')
        
        # Check opt2 is selected
        opt2 = [o for o in options if o.get('value') == 'opt2'][0]
        self.assertIn('selected', opt2.attrs)
    
    def test_change_value_textarea(self):
        """Test changing textarea content."""
        test_content = "Multi-line\ntext content"
        self.writer.change_value('testTextarea', test_content, 'textarea')
        
        element = self.writer.parser.get_element_by_id('testTextarea', 'textarea')
        self.assertEqual(element.string, test_content)
    
    def test_save_to_file(self):
        """Test saving DAF to a file."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False) as f:
            temp_path = f.name
        
        try:
            self.writer.change_value('testField', 'saved value', 'input')
            self.writer.save(temp_path)
            
            # Verify file was created and contains expected content
            self.assertTrue(Path(temp_path).exists())
            
            with open(temp_path, 'r', encoding='utf-8') as f:
                content = f.read()
                self.assertIn('saved value', content)
        finally:
            # Cleanup
            Path(temp_path).unlink(missing_ok=True)
    
    def test_from_file_success(self):
        """Test creating writer from file."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False) as f:
            f.write(self.test_html)
            temp_path = f.name
        
        try:
            writer = DAFWriter.from_file(temp_path)
            self.assertIsInstance(writer, DAFWriter)
            self.assertIsInstance(writer.parser, DAFParser)
        finally:
            Path(temp_path).unlink(missing_ok=True)
    
    def test_change_value_nonexistent_field(self):
        """Test error when trying to change nonexistent field."""
        with self.assertRaises(DAFWriteError):
            self.writer.change_value('nonexistent_field', 'value')
    
    def _get_save_data(self):
        """Helper to get parsed saveData."""
        save_element = self.writer.parser.get_element_by_id('saveData', 'div')
        return json.loads(save_element.text)


class TestDAFWriterAdvanced(unittest.TestCase):
    """Advanced test cases for complex DAFWriter scenarios."""
    
    def test_assessment_specific_fields_constant(self):
        """Test that assessment-specific fields constant is defined correctly."""
        expected_fields = {
            'vaping', 'tobacco', 'brandname', 'manufacturer',
            'concentrations', 'volume', 'otherInfo', 'urlFound',
            'screenshotName'
        }
        self.assertEqual(DAFWriter.ASSESSMENT_SPECIFIC_FIELDS, expected_fields)
    
    def test_writer_has_parser_instance(self):
        """Test that writer maintains a parser instance."""
        html = '<html><div id="saveData">{}</div></html>'
        soup = BeautifulSoup(html, 'html.parser')
        writer = DAFWriter(soup)
        
        self.assertIsInstance(writer.parser, DAFParser)
        self.assertIs(writer.parser.daf, soup)


class TestErrorMessages(unittest.TestCase):
    """Test that error messages are informative."""
    
    def test_parse_error_message_quality(self):
        """Test that parse errors contain useful information."""
        html = '<html><input id="test" /></html>'
        soup = BeautifulSoup(html, 'html.parser')
        parser = DAFParser(soup)
        
        with self.assertRaises(DAFParseError) as context:
            parser.get_element_by_id('missing_id')
        
        error_msg = str(context.exception)
        self.assertIn('missing_id', error_msg)
        self.assertIn('not found', error_msg)
    
    def test_write_error_message_quality(self):
        """Test that write errors contain useful information."""
        html = '''
        <html>
            <input id="test" />
            <div id="saveData">{"test": {"value": "val"}}</div>
        </html>
        '''
        soup = BeautifulSoup(html, 'html.parser')
        writer = DAFWriter(soup)
        
        with self.assertRaises(DAFWriteError) as context:
            writer.change_value('missing_field', 'value')
        
        error_msg = str(context.exception)
        self.assertIn('missing_field', error_msg)
    
    def test_file_not_found_message(self):
        """Test FileNotFoundError message."""
        with self.assertRaises(FileNotFoundError) as context:
            DAFParser.from_file('definitely_does_not_exist.html')
        
        error_msg = str(context.exception)
        self.assertIn('definitely_does_not_exist.html', error_msg)


class TestIntegration(unittest.TestCase):
    """Integration tests for common workflows."""
    
    def test_load_modify_save_workflow(self):
        """Test complete workflow: load, modify, save."""
        test_html = """
        <html>
            <body>
                <input id="field1" value="original" />
                <div id="saveData">{
                    "field1": {"name": "field1", "type": "input", "value": "original"}
                }</div>
            </body>
        </html>
        """
        
        # Create temp file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False) as f:
            f.write(test_html)
            input_path = f.name
        
        output_path = input_path.replace('.html', '_output.html')
        
        try:
            # Load
            writer = DAFWriter.from_file(input_path)
            
            # Modify
            writer.change_value('field1', 'modified', 'input')
            
            # Save
            writer.save(output_path)
            
            # Verify
            parser = DAFParser.from_file(output_path)
            element = parser.get_element_by_id('field1')
            self.assertEqual(element.get('value'), 'modified')
            
        finally:
            Path(input_path).unlink(missing_ok=True)
            Path(output_path).unlink(missing_ok=True)


def run_tests():
    """Run all tests with verbose output."""
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromModule(__import__(__name__))
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return result.wasSuccessful()


if __name__ == '__main__':
    import sys
    success = run_tests()
    sys.exit(0 if success else 1)
