# -*- coding: utf-8 -*-
"""
DAF Parser - v 0.1.0
--------------------
Universal API for extracting inspector data from Digital Assessment Form (DAF) files.

This module provides utilities to parse HTML-based DAF files and extract
inspection data, assessment counts, and inspector information.
"""

import codecs
import re
from pathlib import Path
from typing import Optional, Tuple

from bs4 import BeautifulSoup, Tag
from openpyxl import load_workbook


class DAFParseError(Exception):
    """Custom exception for DAF parsing errors."""
    pass


class DAFParser:
    """
    Parser for Digital Assessment Form (DAF) HTML files.
    
    Provides methods to load, parse, and extract data from DAF files.
    """
    
    def __init__(self, daf_html: BeautifulSoup):
        """
        Initialize the parser with a BeautifulSoup object.
        
        Args:
            daf_html: Parsed BeautifulSoup object of the DAF HTML
        """
        self.daf = daf_html
    
    @classmethod
    def from_file(cls, file_path: str) -> 'DAFParser':
        """
        Create a DAFParser instance from an HTML file.
        
        Args:
            file_path: Path to the HTML file
            
        Returns:
            DAFParser instance
            
        Raises:
            FileNotFoundError: If the file doesn't exist
            DAFParseError: If the file cannot be parsed
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"DAF file not found: {file_path}")
        
        try:
            with codecs.open(file_path, 'r', 'utf-8') as html_file:
                html_content = html_file.read()
            
            daf = BeautifulSoup(html_content, 'html.parser')
            return cls(daf)
        except Exception as e:
            raise DAFParseError(f"Failed to parse DAF file: {e}")
    
    def get_title(self) -> Optional[Tag]:
        """
        Get the title element from the DAF.
        
        Returns:
            The title Tag element, or None if not found
        """
        return self.daf.find('title')
    
    def get_element_by_id(
        self, 
        element_id: str, 
        element_type: str = 'input'
    ) -> Tag:
        """
        Get an HTML element by its ID.
        
        Args:
            element_id: The ID attribute of the element
            element_type: The HTML tag type (default: 'input')
                         Special handling for 'checkbox' and 'radio' types
            
        Returns:
            The found BeautifulSoup Tag element
            
        Raises:
            DAFParseError: If the element is not found
        """
        # Normalize element type for checkbox and radio inputs
        if element_type in ('checkbox', 'radio'):
            element_type = 'input'
        
        element = self.daf.find(element_type, {"id": element_id})
        
        if element is None:
            raise DAFParseError(
                f"Element with id '{element_id}' and type '{element_type}' not found in DAF"
            )
        
        return element
    
    def get_assessment_count(self, container_id: str) -> int:
        """
        Count the number of individual product assessments in a container.
        
        Args:
            container_id: ID of the container div element
            
        Returns:
            Number of assessments found
            
        Raises:
            DAFParseError: If the container is not found
        """
        container = self.get_element_by_id(container_id, 'div')
        
        # Pattern matches assessment IDs like $0_, $1_, etc.
        assessment_pattern = re.compile(r'\$\d+_')
        count = 0
        
        for child in container.children:
            if self._has_id(child):
                if assessment_pattern.match(child['id']):
                    count += 1
        
        return count

    #def get_assessment_count(self, heading_id: str) -> int:
    #    header = self.get_element_by_id(heading_id, 'heading')
    #    return header['count'] + 1
    
    @staticmethod
    def _has_id(element) -> bool:
        """
        Check whether an HTML element has an ID attribute.
        
        Args:
            element: The HTML element to check
            
        Returns:
            True if element has an ID, False otherwise
        """
        try:
            _ = element['id']
            return True
        except (KeyError, TypeError):
            return False
    
    def identify_inspector(
        self, 
        inspector_data_path: str = "inspectors.xlsx"
    ) -> Optional[Tuple]:
        """
        Identify the inspector from the DAF and lookup their details.
        
        Retrieves inspector information (name, phone, email, region) from
        an Excel spreadsheet based on the inspector name in the DAF.
        
        Args:
            inspector_data_path: Path to the Excel file containing inspector data
            
        Returns:
            Tuple containing inspector row data, or None if not found
            
        Raises:
            FileNotFoundError: If the inspector data file doesn't exist
            DAFParseError: If inspector name format is invalid
        """
        path = Path(inspector_data_path)
        if not path.exists():
            raise FileNotFoundError(
                f"Inspector data file not found: {inspector_data_path}"
            )
        
        try:
            inspector_element = self.get_element_by_id('inspector')
            inspector_name = inspector_element.get('value', '').strip()
            
            if not inspector_name:
                raise DAFParseError("Inspector name is empty")
            
            name_parts = inspector_name.split()
            if len(name_parts) < 2:
                raise DAFParseError(
                    f"Inspector name format invalid: '{inspector_name}'. "
                    "Expected 'FirstName LastName'"
                )
            
            first_name = name_parts[0]
            last_name = name_parts[-1]  # Handle middle names
            
            workbook = load_workbook(inspector_data_path, read_only=True)
            worksheet = workbook.active
            
            for row in worksheet.values:
                if row and len(row) >= 2:
                    if row[0] == first_name and row[1] == last_name:
                        workbook.close()
                        return row
            
            workbook.close()
            return None
            
        except DAFParseError:
            raise
        except Exception as e:
            raise DAFParseError(f"Error identifying inspector: {e}")
