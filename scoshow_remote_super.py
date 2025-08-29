"""
ScoShow MQTT Remote Control - Super Enhanced Version
This runs on the remote computer for controlling the client display
Enhanced with Data Paste Pop-up and Improved UI
"""

import sys
import json
import time
import os
import re
import logging
import base64
from datetime import datetime
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QLabel, QPushButton, QLineEdit, 
                             QComboBox, QGroupBox, QGridLayout, QFrame,
                             QFileDialog, QMessageBox, QTextEdit, QTabWidget,
                             QSpinBox, QCheckBox, QDialog, QScrollArea)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QObject
from PyQt5.QtGui import QFont, QColor

try:
    from screeninfo import get_monitors
except ImportError:
    print("Warning: screeninfo not installed. Using default monitor names.")
    def get_monitors():
        return [type('Monitor', (), {'name': f'Monitor {i}', 'width': 1920, 'height': 1080})() for i in range(1, 5)]
        
from mqtt_config import *
import paho.mqtt.client as mqtt

# Setup console logging for debug
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

def debug_print(message):
    """Enhanced debug print with timestamp"""
    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]  # Include milliseconds
    print(f"[{timestamp}] {message}")
    logger.info(message)
    if sys.stdout:  # Check if stdout exists before flushing
        sys.stdout.flush()

class DataInputPopup(QDialog):
    """Pop-up window for pasting and processing data"""
    
    def __init__(self, parent=None, tab_type="rank"):
        super().__init__(parent)
        self.tab_type = tab_type
        self.parent_window = parent
        self.init_ui()
        
    def init_ui(self):
        """Initialize the pop-up UI"""
        self.setWindowTitle(f"Data Input - {self.tab_type.title()}")
        self.setModal(True)
        self.resize(600, 400)
        
        layout = QVBoxLayout(self)
        
        # Instructions - different for final vs rank
        if self.tab_type == "final":
            instructions = QLabel("""
🏆 Final Results Data Input:
Simply paste the member numbers, one per line:
60050
555  
60111
1002431
1012353

(First line = 1st place, second line = 2nd place, etc.)
            """)
        else:
            instructions = QLabel("""
Paste your data here (Tab-separated format):
Round	MB	NAME	Credit	Last Bet
Round 1	60050	HO CUONG DIEU	30900	
Round 1	555	CHWEE WAI ONN	21180	
...
            """)
        instructions.setStyleSheet("font-size: 10px; color: gray; padding: 5px;")
        layout.addWidget(instructions)
        
        # Data input area
        self.data_input = QTextEdit(self)
        if self.tab_type == "final":
            self.data_input.setPlaceholderText("Paste member numbers here, one per line:\n60050\n555\n60111\n...")
        else:
            self.data_input.setPlaceholderText("Paste your data here...")
        layout.addWidget(self.data_input)
        
        # Button layout
        button_layout = QHBoxLayout()
        
        # Check button
        self.check_button = QPushButton("✅ Check Data")
        self.check_button.clicked.connect(self.check_data)
        self.check_button.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                font-weight: bold;
                padding: 8px;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
        """)
        button_layout.addWidget(self.check_button)
        
        # Cancel button
        cancel_button = QPushButton("❌ Cancel")
        cancel_button.clicked.connect(self.reject)
        cancel_button.setStyleSheet("""
            QPushButton {
                background-color: #f44336;
                color: white;
                font-weight: bold;
                padding: 8px;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #da190b;
            }
        """)
        button_layout.addWidget(cancel_button)
        
        layout.addLayout(button_layout)
        
        # Preview area
        self.preview_label = QLabel("Data preview will appear here after checking...")
        self.preview_label.setStyleSheet("background-color: #f0f0f0; padding: 10px; border: 1px solid #ccc; max-height: 100px;")
        self.preview_label.setWordWrap(True)
        layout.addWidget(self.preview_label)
        
    def check_data(self):
        """Process and check the pasted data"""
        raw_data = self.data_input.toPlainText().strip()
        
        if not raw_data:
            QMessageBox.warning(self, "Warning", "No data to process!")
            return
            
        try:
            # Use different parsing for final vs rank
            if self.tab_type == "final":
                parsed_data = self.parse_final_data(raw_data)
            else:
                parsed_data = self.parse_data(raw_data)
            
            if not parsed_data:
                QMessageBox.warning(self, "Warning", "No valid data found!")
                return
                
            # Show preview
            if self.tab_type == "final":
                preview_text = f"Found {len(parsed_data)} final positions:\n"
                for i, row in enumerate(parsed_data[:5]):  # Show first 5 rows
                    preview_text += f"Position {row.get('position', 'N/A')}: {row.get('name', 'N/A')}\n"
            else:
                preview_text = f"Found {len(parsed_data)} rows:\n"
                for i, row in enumerate(parsed_data[:5]):  # Show first 5 rows
                    preview_text += f"Rank {row.get('position', 'N/A')}: Round {row.get('round', 'N/A')}, MB={row.get('mb', 'N/A')}, Name={row.get('name', 'N/A')}\n"
            
            if len(parsed_data) > 5:
                preview_text += f"... and {len(parsed_data) - 5} more rows"
                
            # Debug: Print parsed data details
            debug_print(f"🔍 Parsed data details:")
            for i, row in enumerate(parsed_data):
                if self.tab_type == "final":
                    debug_print(f"   Row {i+1}: Position={row.get('position')}, Name={row.get('name')}")
                else:
                    debug_print(f"   Row {i+1}: Position={row.get('position')}, Round={row.get('round')}, MB={row.get('mb')}, Name={row.get('name')}")
                
            self.preview_label.setText(preview_text)
            
            # Send data to parent
            if self.parent_window:
                self.parent_window.update_fields_from_popup(parsed_data, self.tab_type)
                
            # Ask if user wants to apply
            reply = QMessageBox.question(self, "Apply Data", 
                                       f"Do you want to apply this data to {self.tab_type} fields?",
                                       QMessageBox.Yes | QMessageBox.No)
            
            if reply == QMessageBox.Yes:
                self.accept()
                
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to process data: {str(e)}")
            debug_print(f"❌ Error processing data: {e}")
    
    def parse_final_data(self, raw_data):
        """Parse final results data - simplified version that only requires member numbers"""
        debug_print(f"🏆 Parsing final results data (simplified)")
        debug_print(f"Raw data length: {len(raw_data)} characters")
        debug_print(f"Raw data preview: {raw_data[:200]}...")
        
        rows = raw_data.split('\n')
        parsed_data = []
        
        # Filter out empty rows and clean data
        clean_rows = []
        for row in rows:
            row_stripped = row.strip()
            if row_stripped:
                clean_rows.append(row_stripped)
        
        debug_print(f"🔍 Found {len(clean_rows)} non-empty rows")
        for i, row in enumerate(clean_rows[:10]):  # Show first 10
            debug_print(f"   Row {i+1}: '{row}'")
        
        if not clean_rows:
            debug_print("❌ No data rows found after filtering")
            return parsed_data
        
        # Simple parsing: each line is just a member number
        position = 1
        for row_index, row in enumerate(clean_rows[:5]):  # Only take first 5 for final
            row = row.strip()
            
            # Skip obvious headers or non-numeric content
            if any(word in row.lower() for word in ['round', 'member', 'name', 'position', 'rank']):
                debug_print(f"   Skipping header row: '{row}'")
                continue
            
            # Try to extract member number - could be just a number or part of text
            member_number = None
            
            # If the row is purely numeric, use it directly
            if row.isdigit():
                member_number = row
            else:
                # Try to extract number from text like "60050" or "Member: 60050" 
                numbers = re.findall(r'\b\d{3,}\b', row)  # Find numbers with 3+ digits
                if numbers:
                    member_number = numbers[0]  # Take the first substantial number
            
            if member_number:
                data_row = {
                    'position': position,
                    'name': member_number,
                    'member_id': member_number
                }
                parsed_data.append(data_row)
                debug_print(f"   ✅ Added final position {position}: {member_number}")
                position += 1
            else:
                debug_print(f"   ❌ Could not extract member number from: '{row}'")
        
        debug_print(f"✅ Successfully parsed {len(parsed_data)} final positions")
        return parsed_data
            
    def parse_data(self, raw_data):
        """Parse the raw data into structured format with Round X validation"""
        debug_print(f"🔍 Starting to parse raw data:")
        debug_print(f"Raw data length: {len(raw_data)} characters")
        debug_print(f"Raw data preview: {raw_data[:200]}...")
        
        rows = raw_data.split('\n')
        parsed_data = []
        
        # Filter out empty rows and clean data
        clean_rows = []
        for row in rows:
            row_stripped = row.strip()
            if row_stripped:
                clean_rows.append(row_stripped)
        
        debug_print(f"🔍 Found {len(clean_rows)} non-empty rows")
        for i, row in enumerate(clean_rows[:10]):  # Show first 10
            debug_print(f"   Row {i+1}: '{row}'")
        
        if not clean_rows:
            debug_print("❌ No data rows found after filtering")
            return parsed_data
        
        # Format detection
        columnar_format = False
        line_by_line_format = False
        
        # Check for columnar format - look for rows that have "Round X" and a number on the same line
        for row in clean_rows[:5]:  # Check first 5 rows
            if '\t' in row or ('round' in row.lower() and len(row.split()) >= 2):
                # Check if it looks like "Round 1 60050" or "Round 1\t60050"
                parts = row.split('\t') if '\t' in row else row.split()
                if len(parts) >= 2:
                    # For 3+ parts like "Round 1 60050", check if first two parts form "Round X"
                    if len(parts) >= 3:
                        round_part = f"{parts[0]} {parts[1]}"  # "Round 1"
                        number_part = parts[2]  # The member ID
                    else:
                        round_part = parts[0]  # "Round1" or similar
                        number_part = parts[1]  # The member ID
                    
                    if (re.search(r'round\s*\d+', round_part.lower()) and 
                        number_part.isdigit() and len(number_part) > 2):  # Member IDs are usually longer
                        columnar_format = True
                        break
        
        # Check for line-by-line format - alternating "Round X" and number lines
        if not columnar_format and len(clean_rows) >= 2:
            consecutive_round_lines = 0
            
            for i in range(0, min(len(clean_rows), 10), 2):  # Check pairs
                if i + 1 < len(clean_rows):
                    line1 = clean_rows[i].strip()
                    line2 = clean_rows[i + 1].strip()
                    
                    # Check if line1 is "Round X" and line2 is a number
                    if (re.search(r'^round\s+\d+$', line1.lower()) and 
                        line2.isdigit() and len(line2) > 2):
                        consecutive_round_lines += 1
                    else:
                        break
            
            # If we found at least 2 consecutive pairs, it's likely line-by-line format
            if consecutive_round_lines >= 2:
                line_by_line_format = True
        
        debug_print(f"🔍 Detected format: {'Columnar' if columnar_format else 'Line-by-line' if line_by_line_format else 'Auto-detect'}")
        
        round_number = None
        
        if line_by_line_format:
            debug_print("📋 Using LINE-BY-LINE parsing strategy")
            # Parse line-by-line format: alternating "Round X" and member number lines
            i = 0
            while i < len(clean_rows) - 1:
                row1 = clean_rows[i].strip()
                row2 = clean_rows[i + 1].strip()
                
                debug_print(f"🔍 Processing line-by-line pair {i//2 + 1}: '{row1}' + '{row2}'")
                
                # Check if first row is "Round X" format
                round_match = re.search(r'round\s+(\d+)', row1.lower())
                if round_match and row2.isdigit():
                    current_round = int(round_match.group(1))
                    member_value = row2
                    
                    debug_print(f"   Round info: '{row1}', Member value: '{member_value}'")
                    debug_print(f"   Extracted round number: {current_round}")
                    
                    # Validate consistent round number
                    if round_number is None:
                        round_number = current_round
                        debug_print(f"   Set round number to: {round_number}")
                    elif round_number != current_round:
                        debug_print(f"❌ Inconsistent round number in pair {i//2 + 1}: found 'Round {current_round}', expected 'Round {round_number}'")
                        i += 2
                        continue
                    
                    # Position is based on order in the parsed data
                    position = len(parsed_data) + 1
                    
                    data_row = {
                        'round': round_number,
                        'position': position,
                        'name': member_value,
                        'rank': f"{position}{'st' if position == 1 else 'nd' if position == 2 else 'rd' if position == 3 else 'th'}",
                        'member_id': member_value
                    }
                    parsed_data.append(data_row)
                    debug_print(f"   ✅ Added data row: Position={position}, Round={round_number}, Member={member_value}")
                    
                    i += 2  # Move to next pair
                else:
                    debug_print(f"❌ Invalid pair in lines {i+1}-{i+2}: '{row1}' + '{row2}' (expected 'Round X' + number)")
                    i += 1  # Try next line
                    
        elif columnar_format:
            debug_print("📋 Using COLUMNAR parsing strategy")
            # Parse columnar format: "Round 1\t60050" or "Round 1 60050"
            for row_index, row in enumerate(clean_rows):
                debug_print(f"🔍 Processing columnar row {row_index + 1}: '{row}'")
                
                # Try different separators: tab, multiple spaces, single space, comma
                columns = []
                if '\t' in row:
                    columns = [col.strip() for col in row.split('\t') if col.strip()]
                    debug_print(f"   Using tab separation: {columns}")
                elif '  ' in row:  # Multiple spaces
                    columns = [col.strip() for col in row.split() if col.strip()]
                    debug_print(f"   Using space separation: {columns}")
                elif ',' in row:
                    columns = [col.strip() for col in row.split(',') if col.strip()]
                    debug_print(f"   Using comma separation: {columns}")
                else:
                    columns = [col.strip() for col in row.split() if col.strip()]
                    debug_print(f"   Using default split: {columns}")
                    
                if len(columns) >= 2:
                    # Handle both "Round 1 60050" (3 parts) and "Round1 60050" (2 parts)
                    if len(columns) >= 3 and columns[0].lower() == 'round' and columns[1].isdigit():
                        # Format: "Round 1 60050"
                        round_info = f"{columns[0]} {columns[1]}"
                        member_value = columns[2]
                    elif len(columns) >= 2:
                        # Format: "Round1 60050" or any other 2-column format
                        round_info = columns[0]
                        member_value = columns[1]
                    else:
                        debug_print(f"❌ Unexpected column format in row {row_index + 1}")
                        continue
                    
                    debug_print(f"   Round info: '{round_info}', Member value: '{member_value}'")
                    
                    # Extract and validate round number
                    round_match = re.search(r'round\s*(\d+)', round_info.lower())
                    if not round_match:
                        debug_print(f"❌ Invalid round format in row {row_index + 1}: '{round_info}' (expected 'Round X')")
                        continue
                    
                    current_round = int(round_match.group(1))
                    debug_print(f"   Extracted round number: {current_round}")
                    
                    # Validate consistent round number
                    if round_number is None:
                        round_number = current_round
                        debug_print(f"   Set round number to: {round_number}")
                    elif round_number != current_round:
                        debug_print(f"❌ Inconsistent round number in row {row_index + 1}: found 'Round {current_round}', expected 'Round {round_number}'")
                        continue
                    
                    # Position is based on order in the parsed data
                    position = len(parsed_data) + 1
                    
                    data_row = {
                        'round': round_number,
                        'position': position,
                        'name': member_value,
                        'rank': f"{position}{'st' if position == 1 else 'nd' if position == 2 else 'rd' if position == 3 else 'th'}",
                        'member_id': member_value
                    }
                    parsed_data.append(data_row)
                    debug_print(f"   ✅ Added data row: Position={position}, Round={round_number}, Member={member_value}")
                else:
                    debug_print(f"❌ Insufficient columns in row {row_index + 1}: {len(columns)} columns found, need at least 2")
        else:
            debug_print("📋 Using AUTO-DETECT parsing strategy")
            # Auto-detect and try both formats
            # Try columnar format first
            for row_index, row in enumerate(clean_rows):
                debug_print(f"🔍 Processing auto-detect row {row_index + 1}: '{row}'")
                
                # Try different separators: tab, multiple spaces, single space, comma
                columns = []
                if '\t' in row:
                    columns = [col.strip() for col in row.split('\t') if col.strip()]
                    debug_print(f"   Using tab separation: {columns}")
                elif '  ' in row:  # Multiple spaces
                    columns = [col.strip() for col in row.split() if col.strip()]
                    debug_print(f"   Using space separation: {columns}")
                elif ',' in row:
                    columns = [col.strip() for col in row.split(',') if col.strip()]
                    debug_print(f"   Using comma separation: {columns}")
                else:
                    columns = [col.strip() for col in row.split() if col.strip()]
                    debug_print(f"   Using default split: {columns}")
                    
                if len(columns) >= 2:
                    # Handle both "Round 1 60050" (3 parts) and "Round1 60050" (2 parts)
                    if len(columns) >= 3 and columns[0].lower() == 'round' and columns[1].isdigit():
                        # Format: "Round 1 60050"
                        round_info = f"{columns[0]} {columns[1]}"
                        member_value = columns[2]
                    elif len(columns) >= 2:
                        # Format: "Round1 60050" or any other 2-column format
                        round_info = columns[0]
                        member_value = columns[1]
                    else:
                        debug_print(f"❌ Unexpected column format in row {row_index + 1}")
                        continue
                    
                    debug_print(f"   Round info: '{round_info}', Member value: '{member_value}'")
                    
                    # Extract and validate round number
                    round_match = re.search(r'round\s*(\d+)', round_info.lower())
                    if not round_match:
                        debug_print(f"❌ Invalid round format in row {row_index + 1}: '{round_info}' (expected 'Round X'), skipping")
                        continue
                    
                    current_round = int(round_match.group(1))
                    debug_print(f"   Extracted round number: {current_round}")
                    
                    # Validate consistent round number
                    if round_number is None:
                        round_number = current_round
                        debug_print(f"   Set round number to: {round_number}")
                    elif round_number != current_round:
                        debug_print(f"❌ Inconsistent round number in row {row_index + 1}: found 'Round {current_round}', expected 'Round {round_number}'")
                        continue
                    
                    # Position is based on order in the parsed data
                    position = len(parsed_data) + 1
                    
                    data_row = {
                        'round': round_number,
                        'position': position,
                        'name': member_value,
                        'rank': f"{position}{'st' if position == 1 else 'nd' if position == 2 else 'rd' if position == 3 else 'th'}",
                        'member_id': member_value
                    }
                    parsed_data.append(data_row)
                    debug_print(f"   ✅ Added data row: Position={position}, Round={round_number}, Member={member_value}")
                else:
                    debug_print(f"❌ Insufficient columns in row {row_index + 1}: {len(columns)} columns found, need at least 2")
                    
        debug_print(f"✅ Successfully parsed {len(parsed_data)} rows for Round {round_number}")
        return parsed_data

class MQTTRemoteHandler(QObject):
    """Handle MQTT communication for remote control"""
    
    # Signals
    status_received = pyqtSignal(dict)
    heartbeat_received = pyqtSignal(dict)
    connection_changed = pyqtSignal(bool)
    debug_message = pyqtSignal(str)
    
    def __init__(self):
        super().__init__()
        debug_print("🔧 Initializing MQTT Remote Handler...")
        self.client = mqtt.Client()
        self.connected = False
        
        # Setup MQTT client
        self.setup_mqtt()
        debug_print("✅ MQTT Remote Handler initialized")
        
    def setup_mqtt(self):
        """Setup MQTT client"""
        debug_print("🔧 Setting up MQTT callbacks...")
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.client.on_message = self.on_message
        
        # Set authentication if provided
        if MQTT_USERNAME and MQTT_PASSWORD:
            debug_print(f"🔐 Setting MQTT authentication for user: {MQTT_USERNAME}")
            self.client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
        else:
            debug_print("🔓 No MQTT authentication required")
            
    def connect(self):
        """Connect to MQTT broker"""
        try:
            debug_print(f"🔌 Attempting to connect to MQTT broker: {MQTT_BROKER}:{MQTT_PORT}")
            debug_print(f"📡 Session ID: {UNIQUE_ID}")
            debug_print(f"📋 Topics to subscribe:")
            debug_print(f"   - Status: {MQTT_TOPICS['status']}")
            debug_print(f"   - Heartbeat: {MQTT_TOPICS['heartbeat']}")
            
            self.client.connect(MQTT_BROKER, MQTT_PORT, MQTT_KEEPALIVE)
            self.client.loop_start()
            return True
        except Exception as e:
            debug_print(f"❌ Failed to connect to MQTT broker: {e}")
            return False
            
    def disconnect(self):
        """Disconnect from MQTT broker"""
        debug_print("🔌 Disconnecting from MQTT broker...")
        self.client.loop_stop()
        self.client.disconnect()
        
    def on_connect(self, client, userdata, flags, rc):
        """Callback for when client connects to broker"""
        if rc == 0:
            debug_print("✅ Connected to MQTT broker successfully")
            self.connected = True
            self.connection_changed.emit(True)
            
            # Subscribe to status and heartbeat topics
            debug_print("📡 Subscribing to topics...")
            client.subscribe(MQTT_TOPICS['status'], MQTT_QOS)
            client.subscribe(MQTT_TOPICS['heartbeat'], MQTT_QOS)
            debug_print(f"📬 Subscribed to: {MQTT_TOPICS['status']}")
            debug_print(f"📬 Subscribed to: {MQTT_TOPICS['heartbeat']}")
            
        else:
            debug_print(f"❌ Failed to connect to MQTT broker, return code {rc}")
            self.connected = False
            self.connection_changed.emit(False)
            
    def on_disconnect(self, client, userdata, rc):
        """Callback for when client disconnects from broker"""
        debug_print("🔌 Disconnected from MQTT broker")
        self.connected = False
        self.connection_changed.emit(False)
        
    def on_message(self, client, userdata, msg):
        """Callback for when a message is received"""
        try:
            topic = msg.topic
            payload = json.loads(msg.payload.decode())
            debug_print(f"📨 Message received on {topic}: {payload}")
            
            # Emit debug message to be displayed in the UI
            debug_msg = f"📨 Received on {topic}: {json.dumps(payload, indent=2, ensure_ascii=False)}"
            self.debug_message.emit(debug_msg)
            
            if topic == MQTT_TOPICS['status']:
                self.status_received.emit(payload)
            elif topic == MQTT_TOPICS['heartbeat']:
                self.heartbeat_received.emit(payload)
                
        except Exception as e:
            debug_print(f"❌ Error processing MQTT message: {e}")
            # Emit error message to be displayed in the UI
            self.debug_message.emit(f"❌ Error: {e}")
            
    def send_command(self, command_type, data=None, target_client=None):
        """Send command via MQTT with optional targeting"""
        if not self.connected:
            debug_print("❌ Cannot send command: Not connected to MQTT broker")
            return False
        
        # Determine target and topic
        if target_client and target_client != "all":
            # Use targeted topic for specific client
            base_topic = MQTT_TOPICS.get(command_type, MQTT_TOPICS['commands'])
            topic = f"{base_topic}/{target_client}"
            debug_print(f"🎯 Sending TARGETED command to client: {target_client}")
        else:
            # Use broadcast topic for all clients
            topic = MQTT_TOPICS.get(command_type, MQTT_TOPICS['commands'])
            debug_print(f"📢 Sending BROADCAST command to all clients")
        
        # Ensure data is a dict and add target field
        if data is None:
            data = {}
        if not isinstance(data, dict):
            data = {'message': data}
        
        # Add target field to data payload
        data['target'] = target_client if target_client else "all"
        
        message = json.dumps(data, ensure_ascii=False)
        
        try:
            debug_print(f"📤 SENDING COMMAND TO CLIENT")
            debug_print(f"   Command Type: {command_type}")
            debug_print(f"   Target: {data.get('target', 'all')}")
            debug_print(f"   Topic: {topic}")
            debug_print(f"   Data: {json.dumps(data, indent=2, ensure_ascii=False)}")
            
            result = self.client.publish(topic, message, MQTT_QOS)
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                debug_print(f"✅ Command sent successfully!")
                return True
            else:
                debug_print(f"❌ Failed to send command, RC: {result.rc}")
                return False
        except Exception as e:
            debug_print(f"❌ Error sending command: {e}")
            return False

class ScoShowRemoteControlSuper(QMainWindow):
    """Enhanced ScoShow Remote Control with Data Paste functionality"""
    
    def __init__(self):
        super().__init__()
        debug_print("🚀 Initializing ScoShow Remote Control Super...")
        
        # Initialize MQTT handler
        self.mqtt_handler = None
        self.last_heartbeat = None
        self.client_online = False
        
        # Data storage
        self.current_round = ""
        self.rank_data = {}
        self.final_data = {}
        
        # Initialize variables for compatibility with enhanced version
        self.saved_settings = {}
        self.config_file = "remote_config.json"
        self.current_background = "00"
        self.current_display_mode = "windowed"
        self.current_content_type = None
        self.available_monitors = []
        
        # State management for each monitor
        self.monitor_states = {
            0: {"background": "00", "fullscreen": False, "display_open": False},
            1: {"background": "00", "fullscreen": False, "display_open": False},
            2: {"background": "00", "fullscreen": False, "display_open": False},
            3: {"background": "00", "fullscreen": False, "display_open": False}
        }
        self.current_monitor_index = 0
        
        # Setup default positions (from enhanced version)
        self.default_rank_positions = {
            '1st': "3140,180", '2nd': "3140,269", '3rd': "3140,357", 
            '4th': "3140,446", '5th': "3140,534", '6th': "3140,623", 
            '7th': "3140,711", '8th': "3140,800", '9th': "3140,888", 
            '10th': "3140,976"
        }
        self.default_final_positions = {
            'winner': "3300,150", 'second': "3300,340", 'third': "3300,545", 
            'fourth': "3300,740", 'fifth': "3300,930"
        }
        self.default_round_position = "1320,975"
        
        # Detect monitors
        self.detect_monitors()
        
        # Setup UI
        self.init_ui()
        
        # Setup MQTT
        self.setup_mqtt()
        
        # Setup status check timer
        self.status_timer = QTimer()
        self.status_timer.timeout.connect(self.check_client_status)
        self.status_timer.start(5000)  # Check every 5 seconds
        
        debug_print("✅ ScoShow Remote Control Super initialized")
        
    def detect_monitors(self):
        """Detect available monitors"""
        self.available_monitors = ["Monitor 1 (Primary)", "Monitor 2", "Monitor 3", "Monitor 4"]
        debug_print("🖥️ Using default monitor list")
        
    def update_monitors_from_client(self, monitor_info):
        """Update monitor information received from client"""
        try:
            if monitor_info and isinstance(monitor_info, list):
                debug_print(f"🖥️ Updating monitors from client: {monitor_info}")
                
                # Store the monitor info
                self.available_monitors = monitor_info
                
                # Update both combo boxes
                if hasattr(self, 'monitor_combo'):
                    current_index = self.monitor_combo.currentIndex()
                    self.monitor_combo.clear()
                    for monitor_name in monitor_info:
                        self.monitor_combo.addItem(monitor_name)
                    
                    # Restore selection if valid
                    if current_index < len(monitor_info):
                        self.monitor_combo.setCurrentIndex(current_index)
                    
                if hasattr(self, 'monitor_settings_combo'):
                    current_index = self.monitor_settings_combo.currentIndex()
                    self.monitor_settings_combo.clear()
                    for monitor_name in monitor_info:
                        self.monitor_settings_combo.addItem(monitor_name)
                    
                    # Restore selection if valid
                    if current_index < len(monitor_info):
                        self.monitor_settings_combo.setCurrentIndex(current_index)
                
                # Update spin box range
                if hasattr(self, 'monitor_spin'):
                    self.monitor_spin.setRange(0, len(monitor_info) - 1)
                
                debug_print(f"✅ Monitor list updated with {len(monitor_info)} monitors")
                
        except Exception as e:
            debug_print(f"❌ Error updating monitors from client: {e}")
        
    def init_ui(self):
        """Initialize the user interface"""
        self.setWindowTitle("🎪 ScoShow Remote Control - Super Enhanced")
        self.setGeometry(100, 100, 1000, 700)
        
        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Main layout
        main_layout = QVBoxLayout(central_widget)
        
        # Connection status
        self.create_connection_status(main_layout)
        
        # Tab widget
        self.tab_widget = QTabWidget()
        main_layout.addWidget(self.tab_widget)
        
        # Create tabs
        self.create_display_tab()
        self.create_library_tab()
        self.create_image_viewer_tab()
        self.create_ranking_tab()
        self.create_final_tab()
        self.create_settings_tab()
        
        # Status bar
        self.statusBar().showMessage("Ready")
        
    def create_connection_status(self, main_layout):
        """Create connection status display"""
        status_frame = QFrame()
        status_frame.setFrameStyle(QFrame.StyledPanel)
        status_layout = QHBoxLayout(status_frame)
        
        # MQTT Status
        self.mqtt_status = QLabel("🔴 MQTT: Disconnected")
        self.mqtt_status.setStyleSheet("font-weight: bold; color: red;")
        status_layout.addWidget(self.mqtt_status)
        
        # Client Status
        self.client_status = QLabel("⚫ Client: Unknown")
        self.client_status.setStyleSheet("font-weight: bold; color: gray;")
        status_layout.addWidget(self.client_status)
        
        # Last update
        self.last_update = QLabel("📅 Last: Never")
        status_layout.addWidget(self.last_update)
        
        status_layout.addStretch()
        
        # Target Client Selection
        status_layout.addWidget(QLabel("🎯 Target:"))
        self.target_client_combo = QComboBox()
        self.target_client_combo.addItem("📢 All Clients (Broadcast)")
        self.target_client_combo.addItem("🖥️ This Computer Only")
        self.target_client_combo.setCurrentIndex(0)  # Default to "All Clients (Broadcast)"
        self.target_client_combo.setToolTip("Select which client(s) to send commands to")
        status_layout.addWidget(self.target_client_combo)
        
        # Reconnect button
        reconnect_btn = QPushButton("🔄 Reconnect")
        reconnect_btn.clicked.connect(self.reconnect_mqtt)
        status_layout.addWidget(reconnect_btn)
        
        main_layout.addWidget(status_frame)
        
    def get_target_client(self):
        """Get the currently selected target client"""
        if hasattr(self, 'target_client_combo'):
            selected_index = self.target_client_combo.currentIndex()
            if selected_index == 0:  # "All Clients (Broadcast)"
                return "all"
            elif selected_index == 1:  # "This Computer Only"
                return CLIENT_ID  # Use the client ID from mqtt_config
            else:
                # Custom client selection (if we add more options later)
                return "all"
        return CLIENT_ID  # Default to this computer only
    
    def debug_monitor_states(self):
        """Debug function to show current monitor states"""
        debug_print("🔍 CURRENT MONITOR STATES:")
        for monitor_idx, state in self.monitor_states.items():
            debug_print(f"   Monitor {monitor_idx}: {state}")
        debug_print(f"🎯 Current monitor index: {self.current_monitor_index}")
        debug_print(f"📺 Current display mode: {self.current_display_mode}")
        debug_print(f"🖼️ Current background: {self.current_background}")
        
    def create_display_tab(self):
        """Create display control tab"""
        tab = QWidget()
        self.tab_widget.addTab(tab, "🖥️ Display")
        
        layout = QVBoxLayout(tab)
        
        # Monitor and Background Setup
        setup_group = QGroupBox("🖥️ Setup")
        setup_layout = QGridLayout(setup_group)
        
        # Monitor selection
        setup_layout.addWidget(QLabel("Monitor:"), 0, 0)
        self.monitor_combo = QComboBox()
        for monitor_name in self.available_monitors:
            self.monitor_combo.addItem(monitor_name)
        setup_layout.addWidget(self.monitor_combo, 0, 1)
        
        # Keep spin box for compatibility
        self.monitor_spin = QSpinBox()
        self.monitor_spin.setRange(0, len(self.available_monitors)-1)
        self.monitor_spin.setValue(0)
        self.monitor_spin.hide()
        
        # Sync combo with spin box
        self.monitor_combo.currentIndexChanged.connect(self.monitor_spin.setValue)
        
        # Background folder
        setup_layout.addWidget(QLabel("Background Folder:"), 1, 0)
        self.bg_folder_edit = QLineEdit()
        setup_layout.addWidget(self.bg_folder_edit, 1, 1)
        
        bg_browse_btn = QPushButton("📁 Browse")
        bg_browse_btn.clicked.connect(self.browse_background_folder)
        setup_layout.addWidget(bg_browse_btn, 1, 2)
        
        # Background file selection
        setup_layout.addWidget(QLabel("Background File:"), 2, 0)
        self.bg_file_combo = QComboBox()
        self.bg_file_combo.addItems(["00.jpg (Wait)", "01.png (Ranking)", "02.png (Final)"])
        setup_layout.addWidget(self.bg_file_combo, 2, 1)
        
        load_bg_btn = QPushButton("🔄 Load List")
        load_bg_btn.clicked.connect(self.load_background_list)
        setup_layout.addWidget(load_bg_btn, 2, 2)
        
        layout.addWidget(setup_group)
        
        # Display Controls
        control_group = QGroupBox("🎮 Display Controls")
        control_layout = QGridLayout(control_group)
        
        open_btn = QPushButton("🚀 Open Display")
        open_btn.clicked.connect(self.open_display)
        control_layout.addWidget(open_btn, 0, 0)
        
        close_btn = QPushButton("❌ Close Display")
        close_btn.clicked.connect(self.close_display)
        control_layout.addWidget(close_btn, 0, 1)
        
        fullscreen_btn = QPushButton("🖥️ Toggle Fullscreen")
        fullscreen_btn.clicked.connect(self.toggle_fullscreen)
        control_layout.addWidget(fullscreen_btn, 1, 0)
        
        switch_btn = QPushButton("🔄 Switch Monitor")
        switch_btn.clicked.connect(self.switch_monitor)
        control_layout.addWidget(switch_btn, 1, 1)
        
        layout.addWidget(control_group)
        
        # Background Selection
        bg_group = QGroupBox("🖼️ Background Selection")
        bg_layout = QVBoxLayout(bg_group)
        
        # Quick selection buttons
        quick_layout = QHBoxLayout()
        
        bg00_btn = QPushButton("⏸️ Wait (00)")
        bg00_btn.clicked.connect(lambda: self.show_background("00"))
        quick_layout.addWidget(bg00_btn)
        
        bg01_btn = QPushButton("📊 Ranking (01)")
        bg01_btn.clicked.connect(lambda: self.show_background("01"))
        quick_layout.addWidget(bg01_btn)
        
        bg02_btn = QPushButton("🏆 Final (02)")
        bg02_btn.clicked.connect(lambda: self.show_background("02"))
        quick_layout.addWidget(bg02_btn)
        
        bg_layout.addLayout(quick_layout)
        
        # Custom selection
        custom_layout = QHBoxLayout()
        
        show_selected_btn = QPushButton("🖼️ Show Selected")
        show_selected_btn.clicked.connect(self.show_selected_background)
        custom_layout.addWidget(show_selected_btn)
        
        hide_bg_btn = QPushButton("🙈 Hide Background")
        hide_bg_btn.clicked.connect(self.hide_background)
        custom_layout.addWidget(hide_bg_btn)
        
        bg_layout.addLayout(custom_layout)
        
        layout.addWidget(bg_group)
        
    def create_library_tab(self):
        """Create background library management tab"""
        tab = QWidget()
        self.tab_widget.addTab(tab, "📚 Libraries")
        
        # Scroll area for content
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll.setWidget(scroll_widget)
        
        layout = QVBoxLayout(scroll_widget)
        
        # Local Library Management
        local_group = QGroupBox("📁 Local Library Management")
        local_layout = QVBoxLayout(local_group)
        
        # Available libraries
        local_layout.addWidget(QLabel("Available Background Libraries:"))
        self.library_list_combo = QComboBox()
        self.library_list_combo.currentTextChanged.connect(self.on_library_selection_changed)
        local_layout.addWidget(self.library_list_combo)
        
        # Library actions
        library_actions_layout = QHBoxLayout()
        
        scan_libraries_btn = QPushButton("🔍 Scan Libraries")
        scan_libraries_btn.clicked.connect(self.scan_libraries)
        library_actions_layout.addWidget(scan_libraries_btn)
        
        add_library_btn = QPushButton("➕ Add Library")
        add_library_btn.clicked.connect(self.add_new_library)
        library_actions_layout.addWidget(add_library_btn)
        
        remove_library_btn = QPushButton("🗑️ Remove Library")
        remove_library_btn.clicked.connect(self.remove_library)
        library_actions_layout.addWidget(remove_library_btn)
        
        local_layout.addLayout(library_actions_layout)
        
        # Library info display
        self.library_info_label = QLabel("Select a library to view details...")
        self.library_info_label.setStyleSheet("background-color: #f0f0f0; padding: 10px; border: 1px solid #ccc; max-height: 100px;")
        self.library_info_label.setWordWrap(True)
        local_layout.addWidget(self.library_info_label)
        
        layout.addWidget(local_group)
        
        # Remote Client Management
        remote_group = QGroupBox("📤 Send to Clients")
        remote_layout = QVBoxLayout(remote_group)
        
        # Target selection
        target_layout = QHBoxLayout()
        target_layout.addWidget(QLabel("Target:"))
        self.library_target_combo = QComboBox()
        self.library_target_combo.addItems(["📡 Broadcast (All Clients)", "🎯 Targeted Client"])
        target_layout.addWidget(self.library_target_combo)
        target_layout.addStretch()
        remote_layout.addLayout(target_layout)
        
        # Send actions
        send_actions_layout = QHBoxLayout()
        
        send_list_btn = QPushButton("📋 Send Library List")
        send_list_btn.clicked.connect(self.send_library_list)
        send_actions_layout.addWidget(send_list_btn)
        
        send_library_btn = QPushButton("📥 Send Selected Library")
        send_library_btn.clicked.connect(self.send_selected_library)
        send_actions_layout.addWidget(send_library_btn)
        
        remote_layout.addLayout(send_actions_layout)
        
        # Send status
        self.send_status_label = QLabel("Ready to send libraries...")
        self.send_status_label.setStyleSheet("color: gray; font-style: italic;")
        remote_layout.addWidget(self.send_status_label)
        
        layout.addWidget(remote_group)
        
        # Set the scroll area as the main widget
        tab_layout = QVBoxLayout(tab)
        tab_layout.addWidget(scroll)
        
        # Initialize library scanning
        self.scan_libraries()
        
    def create_image_viewer_tab(self):
        """Create custom image viewer tab"""
        tab = QWidget()
        self.tab_widget.addTab(tab, "🖼️ Custom Images")
        
        # Scroll area for content
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll.setWidget(scroll_widget)
        
        layout = QVBoxLayout(scroll_widget)
        
        # Image Source Selection
        source_group = QGroupBox("📁 Image Source")
        source_layout = QVBoxLayout(source_group)
        
        # Image folder selection
        folder_layout = QHBoxLayout()
        folder_layout.addWidget(QLabel("Image Folder:"))
        self.image_folder_edit = QLineEdit()
        self.image_folder_edit.setPlaceholderText("Select folder containing images...")
        folder_layout.addWidget(self.image_folder_edit)
        
        browse_folder_btn = QPushButton("📁 Browse")
        browse_folder_btn.clicked.connect(self.browse_image_folder)
        folder_layout.addWidget(browse_folder_btn)
        
        source_layout.addLayout(folder_layout)
        
        # Image list
        source_layout.addWidget(QLabel("Available Images:"))
        self.image_list_combo = QComboBox()
        self.image_list_combo.currentTextChanged.connect(self.on_image_selection_changed)
        source_layout.addWidget(self.image_list_combo)
        
        # Refresh button
        refresh_btn = QPushButton("🔄 Refresh List")
        refresh_btn.clicked.connect(self.refresh_image_list)
        source_layout.addWidget(refresh_btn)
        
        layout.addWidget(source_group)
        
        # Image Preview
        preview_group = QGroupBox("👁️ Preview")
        preview_layout = QVBoxLayout(preview_group)
        
        self.image_preview_label = QLabel("No image selected")
        self.image_preview_label.setStyleSheet("background-color: #f0f0f0; padding: 20px; border: 1px solid #ccc; min-height: 200px;")
        self.image_preview_label.setAlignment(Qt.AlignCenter)
        self.image_preview_label.setScaledContents(True)
        preview_layout.addWidget(self.image_preview_label)
        
        # Image info
        self.image_info_label = QLabel("Select an image to view details...")
        self.image_info_label.setStyleSheet("color: gray; font-style: italic;")
        preview_layout.addWidget(self.image_info_label)
        
        layout.addWidget(preview_group)
        
        # Send to Client
        send_group = QGroupBox("📤 Send to Client")
        send_layout = QVBoxLayout(send_group)
        
        # Target selection
        target_layout = QHBoxLayout()
        target_layout.addWidget(QLabel("Target:"))
        self.image_target_combo = QComboBox()
        self.image_target_combo.addItems(["📡 Broadcast (All Clients)", "🎯 Targeted Client"])
        target_layout.addWidget(self.image_target_combo)
        target_layout.addStretch()
        send_layout.addLayout(target_layout)
        
        # Send actions
        send_actions_layout = QHBoxLayout()
        
        send_image_btn = QPushButton("📥 Send Image to Client")
        send_image_btn.clicked.connect(self.send_image_to_client)
        send_actions_layout.addWidget(send_image_btn)
        
        show_image_btn = QPushButton("🖼️ Show on Client Display")
        show_image_btn.clicked.connect(self.show_image_on_client)
        send_actions_layout.addWidget(show_image_btn)
        
        toggle_fullscreen_btn = QPushButton("⛶ Toggle Fullscreen")
        toggle_fullscreen_btn.clicked.connect(self.toggle_fullscreen_on_client)
        send_actions_layout.addWidget(toggle_fullscreen_btn)
        
        send_layout.addLayout(send_actions_layout)
        
        # Send status
        self.image_send_status_label = QLabel("Ready to send images...")
        self.image_send_status_label.setStyleSheet("color: gray; font-style: italic;")
        send_layout.addWidget(self.image_send_status_label)
        
        layout.addWidget(send_group)
        
        # Set the scroll area as the main widget
        tab_layout = QVBoxLayout(tab)
        tab_layout.addWidget(scroll)
        
    def create_ranking_tab(self):
        """Create ranking input tab with enhanced data paste functionality"""
        tab = QWidget()
        self.tab_widget.addTab(tab, "🏆 Ranking")
        
        # Scroll area for content
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll.setWidget(scroll_widget)
        
        layout = QVBoxLayout(scroll_widget)
        
        # Font Settings
        font_group = QGroupBox("🔤 Font Settings")
        font_layout = QHBoxLayout(font_group)
        
        font_layout.addWidget(QLabel("Font:"))
        self.rank_font_combo = QComboBox()
        self.rank_font_combo.addItems(["arial.ttf", "times.ttf", "calibri.ttf"])
        font_layout.addWidget(self.rank_font_combo)
        
        font_layout.addWidget(QLabel("Size:"))
        self.rank_font_size = QSpinBox()
        self.rank_font_size.setRange(10, 200)
        self.rank_font_size.setValue(80)
        font_layout.addWidget(self.rank_font_size)
        
        font_layout.addWidget(QLabel("Color:"))
        self.rank_font_color = QComboBox()
        self.rank_font_color.addItems(["white", "black", "red", "blue", "yellow"])
        font_layout.addWidget(self.rank_font_color)
        
        layout.addWidget(font_group)
        
        # Round information
        round_group = QGroupBox("Round Information")
        round_layout = QHBoxLayout(round_group)
        
        round_layout.addWidget(QLabel("Round:"))
        self.round_edit = QLineEdit()
        self.round_edit.setPlaceholderText("e.g., Round 1")
        round_layout.addWidget(self.round_edit)
        
        round_layout.addWidget(QLabel("Position:"))
        self.round_pos_edit = QLineEdit(self.default_round_position)
        round_layout.addWidget(self.round_pos_edit)
        
        layout.addWidget(round_group)
        
        # Data input controls
        input_group = QGroupBox("Data Input")
        input_layout = QVBoxLayout(input_group)
        
        # Paste data button
        paste_btn = QPushButton("📋 Paste Ranking Data")
        paste_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                font-weight: bold;
                padding: 10px;
                border: none;
                border-radius: 5px;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
        """)
        paste_btn.clicked.connect(lambda: self.open_data_popup("rank"))
        input_layout.addWidget(paste_btn)
        
        layout.addWidget(input_group)
        
        # Ranking fields
        ranking_group = QGroupBox("Ranking Data")
        ranking_layout = QGridLayout(ranking_group)
        
        self.rank_edits = {}
        self.rank_pos_edits = {}
        positions = ["1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "9th", "10th"]
        
        for i, pos in enumerate(positions):
            row = i // 2
            col = (i % 2) * 3
            
            ranking_layout.addWidget(QLabel(f"{pos}:"), row, col)
            
            edit = QLineEdit()
            edit.setPlaceholderText(f"Enter {pos} place name")
            edit.setAlignment(Qt.AlignCenter)  # Căn lề trung tâm cho membership numbers
            self.rank_edits[pos] = edit
            ranking_layout.addWidget(edit, row, col + 1)
            
            pos_edit = QLineEdit(self.default_rank_positions.get(pos, "2980,125"))
            pos_edit.setMaximumWidth(80)
            self.rank_pos_edits[pos] = pos_edit
            ranking_layout.addWidget(pos_edit, row, col + 2)
            
        layout.addWidget(ranking_group)
        
        # Apply button
        apply_btn = QPushButton("✅ Apply Ranking")
        apply_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                font-weight: bold;
                padding: 10px;
                border: none;
                border-radius: 5px;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
        """)
        apply_btn.clicked.connect(self.apply_ranking)
        layout.addWidget(apply_btn)
        
        # Set the scroll area as the tab's main widget
        tab_layout = QVBoxLayout(tab)
        tab_layout.addWidget(scroll)
        
    def create_final_tab(self):
        """Create final results tab with enhanced data paste functionality"""
        tab = QWidget()
        self.tab_widget.addTab(tab, "🎖️ Final")
        
        # Scroll area for content
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll.setWidget(scroll_widget)
        
        layout = QVBoxLayout(scroll_widget)
        
        # Font Settings
        font_group = QGroupBox("🔤 Font Settings")
        font_layout = QHBoxLayout(font_group)
        
        font_layout.addWidget(QLabel("Font Size:"))
        self.final_font_size = QSpinBox()
        self.final_font_size.setRange(10, 200)
        self.final_font_size.setValue(120)
        font_layout.addWidget(self.final_font_size)
        
        font_layout.addWidget(QLabel("(Uses same font & color as ranking)"))
        
        layout.addWidget(font_group)
        
        # Data input controls
        input_group = QGroupBox("Data Input")
        input_layout = QVBoxLayout(input_group)
        
        # Paste data button
        paste_btn = QPushButton("📋 Paste Final Results Data")
        paste_btn.setStyleSheet("""
            QPushButton {
                background-color: #FF9800;
                color: white;
                font-weight: bold;
                padding: 10px;
                border: none;
                border-radius: 5px;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #F57C00;
            }
        """)
        paste_btn.clicked.connect(lambda: self.open_data_popup("final"))
        input_layout.addWidget(paste_btn)
        
        layout.addWidget(input_group)
        
        # Final results fields
        final_group = QGroupBox("Final Results")
        final_layout = QGridLayout(final_group)
        
        self.final_edits = {}
        self.final_pos_edits = {}
        final_labels = {
            'winner': '🥇 1st Place:', 'second': '🥈 2nd Place:', 'third': '🥉 3rd Place:',
            'fourth': '🏅 4th Place:', 'fifth': '🎖️ 5th Place:'
        }
        
        for i, (key, label) in enumerate(final_labels.items()):
            final_layout.addWidget(QLabel(label), i, 0)
            
            edit = QLineEdit()
            edit.setPlaceholderText(f"Enter {label.split()[1]} name")
            edit.setAlignment(Qt.AlignCenter)  # Căn lề trung tâm cho membership numbers
            self.final_edits[key] = edit
            final_layout.addWidget(edit, i, 1)
            
            pos_edit = QLineEdit(self.default_final_positions.get(key, "3000,80"))
            pos_edit.setMaximumWidth(80)
            self.final_pos_edits[key] = pos_edit
            final_layout.addWidget(pos_edit, i, 2)
            
        layout.addWidget(final_group)
        
        # Apply button
        apply_btn = QPushButton("🏆 Apply Final Results")
        apply_btn.setStyleSheet("""
            QPushButton {
                background-color: #FF5722;
                color: white;
                font-weight: bold;
                padding: 10px;
                border: none;
                border-radius: 5px;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #E64A19;
            }
        """)
        apply_btn.clicked.connect(self.apply_final_results)
        layout.addWidget(apply_btn)
        
        # Set the scroll area as the tab's main widget
        tab_layout = QVBoxLayout(tab)
        tab_layout.addWidget(scroll)
        
    def create_settings_tab(self):
        """Create settings and debug tab"""
        tab = QWidget()
        self.tab_widget.addTab(tab, "⚙️ Settings")
        
        layout = QVBoxLayout(tab)
        
        # Monitor settings
        monitor_group = QGroupBox("Monitor Settings")
        monitor_layout = QGridLayout(monitor_group)
        
        self.monitor_settings_combo = QComboBox()
        for monitor_name in self.available_monitors:
            self.monitor_settings_combo.addItem(monitor_name)
                
        monitor_layout.addWidget(QLabel("Target Monitor:"), 0, 0)
        monitor_layout.addWidget(self.monitor_settings_combo, 0, 1)
        
        layout.addWidget(monitor_group)
        
        # Debug area
        debug_group = QGroupBox("Debug Information")
        debug_layout = QVBoxLayout(debug_group)
        
        self.debug_text = QTextEdit()
        self.debug_text.setMaximumHeight(200)
        self.debug_text.setReadOnly(True)
        debug_layout.addWidget(self.debug_text)
        
        # Debug buttons
        debug_button_layout = QHBoxLayout()
        
        info_btn = QPushButton("📋 Request Client Info")
        info_btn.clicked.connect(self.request_client_info)
        debug_button_layout.addWidget(info_btn)
        
        test_btn = QPushButton("🔍 Test Connection")
        test_btn.clicked.connect(self.test_connection)
        debug_button_layout.addWidget(test_btn)
        
        clear_btn = QPushButton("🗑️ Clear Debug")
        clear_btn.clicked.connect(lambda: self.debug_text.clear())
        debug_button_layout.addWidget(clear_btn)
        
        debug_layout.addLayout(debug_button_layout)
        layout.addWidget(debug_group)
        
        layout.addStretch()
        
    def open_data_popup(self, tab_type):
        """Open the data input popup"""
        debug_print(f"🎪 Opening data popup for {tab_type}")
        popup = DataInputPopup(self, tab_type)
        result = popup.exec_()
        
        if result == QDialog.Accepted:
            debug_print(f"✅ Data popup accepted for {tab_type}")
        else:
            debug_print(f"❌ Data popup cancelled for {tab_type}")
            
    def update_fields_from_popup(self, parsed_data, tab_type):
        """Update fields based on data from popup"""
        debug_print(f"📊 Updating {tab_type} fields with {len(parsed_data)} rows")
        
        if not parsed_data:
            debug_print("❌ No parsed data to update fields")
            return
            
        # Update round information
        if parsed_data[0].get('round'):
            self.round_edit.setText(str(parsed_data[0]['round']))
            
        if tab_type == "rank":
            # Update ranking fields with new data structure
            positions = ["1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "9th", "10th"]
            for i, row in enumerate(parsed_data[:10]):  # Only take first 10 for ranking
                if i < len(positions):
                    pos = positions[i]
                    if pos in self.rank_edits:
                        name = row.get('name', '')  # This is the rank value from column 2
                        self.rank_edits[pos].setText(name)
                        debug_print(f"✅ Updated {pos}: {name}")
                        
        elif tab_type == "final":
            # Update final results fields
            final_keys = ['winner', 'second', 'third', 'fourth', 'fifth']
            for i, row in enumerate(parsed_data[:5]):  # Only take first 5 for final
                if i < len(final_keys):
                    key = final_keys[i]
                    if key in self.final_edits:
                        name = row.get('name', '')
                        self.final_edits[key].setText(name)
                        debug_print(f"✅ Updated {key}: {name}")
                        
        debug_print(f"✅ Fields updated successfully for {tab_type}")
        
    def setup_mqtt(self):
        """Setup MQTT handler"""
        debug_print("🔧 Setting up MQTT handler...")
        self.mqtt_handler = MQTTRemoteHandler()
        
        # Connect signals
        self.mqtt_handler.connection_changed.connect(self.handle_connection_changed)
        self.mqtt_handler.status_received.connect(self.handle_status_received)
        self.mqtt_handler.heartbeat_received.connect(self.handle_heartbeat_received)
        self.mqtt_handler.debug_message.connect(self.handle_debug_message)
        
        # Connect to broker
        if self.mqtt_handler.connect():
            debug_print("✅ MQTT connection initiated")
        else:
            debug_print("❌ Failed to initiate MQTT connection")
            
    def handle_debug_message(self, message):
        """Handle debug message from MQTT handler"""
        self.debug_text.append(message)
            
    def handle_connection_changed(self, connected):
        """Handle MQTT connection status change"""
        if connected:
            self.mqtt_status.setText("🟢 MQTT: Connected")
            self.mqtt_status.setStyleSheet("font-weight: bold; color: green;")
            debug_print("✅ MQTT connection established")
        else:
            self.mqtt_status.setText("🔴 MQTT: Disconnected")
            self.mqtt_status.setStyleSheet("font-weight: bold; color: red;")
            debug_print("❌ MQTT connection lost")
            
    def handle_status_received(self, data):
        """Handle status message from client"""
        debug_print(f"📊 Status received: {data}")
        self.last_update.setText(f"📅 Last: {datetime.now().strftime('%H:%M:%S')}")
        
        status = data.get('status', 'unknown')
        message = data.get('message', '')
        timestamp = data.get('timestamp', time.time())
        
        debug_print("🎯 CLIENT STATUS UPDATE RECEIVED:")
        debug_print(f"   Status: {status}")
        debug_print(f"   Message: {message}")
        debug_print(f"   Timestamp: {timestamp}")
        debug_print(f"   Time: {time.strftime('%H:%M:%S', time.localtime(timestamp))}")
        
        # Add status info to debug text
        status_msg = f"🎯 STATUS: {status} - {message} ({time.strftime('%H:%M:%S', time.localtime(timestamp))})"
        self.debug_text.append(status_msg)
        
        # Check for additional data in status
        if 'display_info' in data:
            debug_print(f"   Display Info: {data['display_info']}")
            self.debug_text.append(f"   Display Info: {data['display_info']}")
        if 'monitor_info' in data:
            debug_print(f"   Monitor Info: {data['monitor_info']}")
            self.debug_text.append(f"   Monitor Info: {data['monitor_info']}")
            # Update monitor info when received
            self.update_monitors_from_client(data['monitor_info'])
        if 'background_folder' in data:
            debug_print(f"   Background Folder: {data['background_folder']}")
            self.debug_text.append(f"   Background Folder: {data['background_folder']}")
        if 'error_details' in data:
            debug_print(f"   Error: {data['error_details']}")
            self.debug_text.append(f"   ❌ Error: {data['error_details']}")
        if 'command_result' in data:
            debug_print(f"   Command Result: {data['command_result']}")
        
        # Update client status
        if status == 'online':
            debug_print("✅ Client is ONLINE and ready!")
            self.client_status.setText("🟢 Client: Online")
            self.client_status.setStyleSheet("font-weight: bold; color: green;")
        elif status == 'error':
            debug_print("❌ Client reported an ERROR!")
            self.client_status.setText("🔴 Client: Error")
            self.client_status.setStyleSheet("font-weight: bold; color: red;")
        else:
            debug_print(f"ℹ️ Client status: {status}")
            self.client_status.setText(f"🔵 Client: {status.title()}")
            self.client_status.setStyleSheet("font-weight: bold; color: blue;")
            
        # Add detailed status to debug text
        status_text = f"[{datetime.now().strftime('%H:%M:%S')}] Status: {status}"
        if message:
            status_text += f" - {message}"
        
        # Add extra details for client info responses
        if 'display_info' in data:
            status_text += f"\nDisplay Info: {data['display_info']}"
        if 'monitor_info' in data:
            status_text += f"\nMonitor Info: {data['monitor_info']}"
        if 'background_folder' in data:
            status_text += f"\nBackground Folder: {data['background_folder']}"
        if 'error_details' in data:
            status_text += f"\nError: {data['error_details']}"
        if 'command_result' in data:
            status_text += f"\nCommand Result: {data['command_result']}"
            
        status_text += "\n"
        if hasattr(self, 'debug_text'):
            self.debug_text.append(status_text)
        
    def handle_heartbeat_received(self, data):
        """Handle heartbeat from client"""
        self.last_heartbeat = datetime.now()
        self.client_online = True
        self.client_status.setText("🟢 Client: Online")
        self.client_status.setStyleSheet("font-weight: bold; color: green;")
        
        timestamp = data.get('timestamp', time.time())
        time_str = time.strftime("%H:%M:%S", time.localtime(timestamp))
        
        debug_print("💓 CLIENT HEARTBEAT RECEIVED:")
        debug_print(f"   Timestamp: {timestamp}")
        debug_print(f"   Time: {time_str}")
        
        # Extract and display detailed heartbeat info
        if 'display_status' in data:
            debug_print(f"   Display Status: {data['display_status']}")
        if 'current_background' in data:
            debug_print(f"   Current Background: {data['current_background']}")
        if 'system_info' in data:
            sys_info = data['system_info']
            debug_print(f"   System Info:")
            for key, value in sys_info.items():
                debug_print(f"     - {key}: {value}")
        if 'client_version' in data:
            debug_print(f"   Client Version: {data['client_version']}")
        if 'uptime' in data:
            debug_print(f"   Client Uptime: {data['uptime']} seconds")
        if 'monitor_info' in data:
            debug_print(f"   Monitor Info: {data['monitor_info']}")
            # Update monitors from client heartbeat
            self.update_monitors_from_client(data['monitor_info'])
        
        debug_print("💓 Heartbeat processed successfully")
            
        # Update debug text with detailed heartbeat info
        heartbeat_msg = f"💓 HEARTBEAT ({time_str}): "
        if 'display_status' in data:
            heartbeat_msg += f"Display: {data['display_status']}, "
        if 'current_background' in data:
            heartbeat_msg += f"Background: {data['current_background']}, "
        if 'client_version' in data:
            heartbeat_msg += f"Version: {data['client_version']}"
        
        self.debug_text.append(heartbeat_msg)
        
    def check_client_status(self):
        """Check if client is still online based on heartbeat"""
        if self.last_heartbeat:
            time_diff = (datetime.now() - self.last_heartbeat).total_seconds()
            if time_diff > 30:  # No heartbeat for 30 seconds
                self.client_online = False
                self.client_status.setText("🔴 Client: Offline")
                self.client_status.setStyleSheet("font-weight: bold; color: red;")
                debug_print("⚠️ Client appears to be offline (no heartbeat)")
                
    def browse_background_folder(self):
        """Browse for background folder"""
        folder = QFileDialog.getExistingDirectory(self, "Select Background Folder")
        if folder:
            self.bg_folder_edit.setText(folder)
            debug_print(f"📁 Background folder selected: {folder}")
            
            # Send background folder to client
            target_client = self.get_target_client()
            data = {
                'action': 'set_background_folder',
                'background_folder': folder
            }
            
            if self.mqtt_handler.send_command('set_background_folder', data, target_client):
                debug_print(f"📤 Sent background folder to target: {target_client}, folder: {folder}")
            else:
                debug_print(f"❌ Failed to send background folder to client")
                
    def load_background_list(self):
        """Load background files from selected folder"""
        folder = self.bg_folder_edit.text()
        if not folder or not os.path.exists(folder):
            QMessageBox.warning(self, "Warning", "Please select a valid background folder first!")
            return
            
        try:
            self.bg_file_combo.clear()
            
            # Add default options
            self.bg_file_combo.addItem("00.jpg (Wait)")
            self.bg_file_combo.addItem("01.png (Ranking)")
            self.bg_file_combo.addItem("02.png (Final)")
            
            # Scan folder for image files
            image_extensions = ['.jpg', '.jpeg', '.png', '.bmp', '.gif']
            files = []
            
            for file in os.listdir(folder):
                if any(file.lower().endswith(ext) for ext in image_extensions):
                    files.append(file)
                    
            # Sort files
            files.sort()
            
            # Add custom files if any
            for file in files:
                if not file.startswith(('00.', '01.', '02.')):
                    self.bg_file_combo.addItem(f"{file}")
                    
            debug_print(f"📂 Loaded {len(files)} background files from: {folder}")
            
        except Exception as e:
            debug_print(f"❌ Error loading background list: {e}")
            QMessageBox.critical(self, "Error", f"Failed to load background list:\n{e}")
            
    def open_display(self):
        """Send open display command"""
        target_client = self.get_target_client()
        data = {
            'action': 'open_display',
            'monitor_index': self.monitor_spin.value(),
            'background_folder': self.bg_folder_edit.text()
        }
        
        if self.mqtt_handler.send_command('commands', data, target_client):
            # Update current monitor index and state
            self.current_monitor_index = self.monitor_spin.value()
            self.monitor_states[self.current_monitor_index]["display_open"] = True
            
            debug_print(f"📤 Sent open display command to target: {target_client}")
            debug_print(f"💾 Set monitor {self.current_monitor_index} display_open to True")
            
            if hasattr(self, 'status_log'):
                self.status_log.append(f"[{time.strftime('%H:%M:%S')}] SENT: Open display command to {target_client}")
            # Tự động hiển thị WAIT(00) sau khi mở display
            QTimer.singleShot(1000, lambda: self.show_background("00"))
        else:
            debug_print("❌ Failed to send open display command")
            QMessageBox.warning(self, "Error", "Failed to send command - MQTT not connected")
            
    def close_display(self):
        """Send close display command"""
        target_client = self.get_target_client()
        data = {'action': 'close_display'}
        
        if self.mqtt_handler.send_command('commands', data, target_client):
            # Update current monitor state
            self.monitor_states[self.current_monitor_index]["display_open"] = False
            self.monitor_states[self.current_monitor_index]["fullscreen"] = False
            self.current_display_mode = "windowed"
            
            debug_print(f"📤 Sent close display command to target: {target_client}")
            debug_print(f"💾 Set monitor {self.current_monitor_index} display_open to False")
            
            if hasattr(self, 'status_log'):
                self.status_log.append(f"[{time.strftime('%H:%M:%S')}] SENT: Close display command to {target_client}")
        else:
            debug_print("❌ Failed to send close display command")
            QMessageBox.warning(self, "Error", "Failed to send command - MQTT not connected")
            
    def toggle_fullscreen(self):
        """Send toggle fullscreen command"""
        target_client = self.get_target_client()
        data = {'action': 'toggle_fullscreen'}
        
        if self.mqtt_handler.send_command('commands', data, target_client):
            # Chuyển đổi trạng thái hiển thị
            self.current_display_mode = 'fullscreen' if self.current_display_mode == 'windowed' else 'windowed'
            
            # Update current monitor state
            self.monitor_states[self.current_monitor_index]["fullscreen"] = (self.current_display_mode == "fullscreen")
            
            debug_print(f"📤 Sent toggle fullscreen command to target: {target_client}")
            debug_print(f"💾 Updated monitor {self.current_monitor_index} fullscreen state to: {self.current_display_mode}")
            
            if hasattr(self, 'status_log'):
                self.status_log.append(f"[{time.strftime('%H:%M:%S')}] SENT: Toggle fullscreen command to {target_client} (now {self.current_display_mode})")
        else:
            debug_print("❌ Failed to send toggle fullscreen command")
            QMessageBox.warning(self, "Error", "Failed to send command - MQTT not connected")
            
    def switch_monitor(self):
        """Send switch monitor command with state preservation"""
        target_client = self.get_target_client()
        selected_monitor = self.monitor_spin.value()
        
        # Debug current state before switching
        debug_print("🔄 BEFORE SWITCHING:")
        self.debug_monitor_states()
        
        # Save current monitor state before switching
        self.save_current_monitor_state()
        
        # Update current monitor index
        old_monitor = self.current_monitor_index
        self.current_monitor_index = selected_monitor
        
        debug_print(f"🔄 Switching from monitor {old_monitor} to monitor {selected_monitor}")
        debug_print(f"💾 Saved state for monitor {old_monitor}: {self.monitor_states[old_monitor]}")
        debug_print(f"🔍 Loading state for monitor {selected_monitor}: {self.monitor_states[selected_monitor]}")
        
        data = {
            'action': 'switch_monitor',
            'monitor_index': selected_monitor
        }
        
        if self.mqtt_handler.send_command('commands', data, target_client):
            debug_print(f"📤 Sent switch monitor command to target: {target_client}, monitor: {selected_monitor}")
            
            # Wait a moment for monitor switch to complete, then restore state
            QTimer.singleShot(1000, self.restore_monitor_state)
            
            if hasattr(self, 'status_log'):
                self.status_log.append(f"[{time.strftime('%H:%M:%S')}] SENT: Switch to monitor {selected_monitor} on {target_client}")
        else:
            debug_print("❌ Failed to send switch monitor command")
            QMessageBox.warning(self, "Error", "Failed to send command - MQTT not connected")
            
    def show_background(self, bg_id):
        """Send show background command"""
        target_client = self.get_target_client()
        self.current_background = bg_id
        self.current_content_type = 'background'
        
        # Update current monitor state
        self.monitor_states[self.current_monitor_index]["background"] = bg_id
        
        # Use "display" topic like in enhanced version
        data = {
            'action': 'show_background',
            'background_id': bg_id
        }
        
        # Send to display topic instead of commands
        if self.mqtt_handler.send_command('display', data, target_client):
            debug_print(f"📤 Sent show background command to target: {target_client}, bg_id: {bg_id}")
            debug_print(f"💾 Updated monitor {self.current_monitor_index} background state to: {bg_id}")
            if hasattr(self, 'status_log'):
                self.status_log.append(f"[{time.strftime('%H:%M:%S')}] SENT: Show background {bg_id} on {target_client}")
        else:
            debug_print(f"❌ Failed to send show background command: {bg_id}")
            QMessageBox.warning(self, "Error", "Failed to send command - MQTT not connected")
    
    def save_current_monitor_state(self):
        """Save current monitor state before switching"""
        current_state = self.monitor_states[self.current_monitor_index]
        current_state["background"] = self.current_background
        current_state["fullscreen"] = (self.current_display_mode == "fullscreen")
        current_state["display_open"] = True  # Assume display is open if we're switching
        
        debug_print(f"💾 Saved state for monitor {self.current_monitor_index}: {current_state}")
    
    def restore_monitor_state(self):
        """Restore state for the newly switched monitor"""
        target_state = self.monitor_states[self.current_monitor_index]
        target_client = self.get_target_client()
        
        debug_print(f"🔄 Restoring state for monitor {self.current_monitor_index}: {target_state}")
        
        # Restore background
        if target_state["background"]:
            debug_print(f"🖼️ Restoring background: {target_state['background']}")
            self.show_background(target_state["background"])
            
            # Wait before applying fullscreen state
            if target_state["fullscreen"]:
                debug_print(f"🖥️ Restoring fullscreen mode")
                QTimer.singleShot(1500, self.restore_fullscreen_state)
            else:
                debug_print(f"🪟 Keeping windowed mode")
        
        # Update UI to reflect current state
        self.current_background = target_state["background"]
        self.current_display_mode = "fullscreen" if target_state["fullscreen"] else "windowed"
        
        # Debug final state after switching
        QTimer.singleShot(2000, lambda: (
            debug_print("🔄 AFTER SWITCHING:"),
            self.debug_monitor_states()
        ))
    
    def restore_fullscreen_state(self):
        """Restore fullscreen state after background is set"""
        target_client = self.get_target_client()
        data = {
            'action': 'toggle_fullscreen'
        }
        
        if self.mqtt_handler.send_command('commands', data, target_client):
            debug_print(f"📤 Sent restore fullscreen command to target: {target_client}")
            self.current_display_mode = "fullscreen"
        else:
            debug_print("❌ Failed to restore fullscreen state")
            
    def show_selected_background(self):
        """Show background selected from combo box"""
        selected_text = self.bg_file_combo.currentText()
        if not selected_text:
            return
            
        # Extract background ID from combo box text
        if "00." in selected_text or "(Wait)" in selected_text:
            bg_id = "00"
        elif "01." in selected_text or "(Ranking)" in selected_text:
            bg_id = "01"
        elif "02." in selected_text or "(Final)" in selected_text:
            bg_id = "02"
        else:
            # Custom background file
            bg_id = selected_text.split()[0]  # Get filename part
            
        self.show_background(bg_id)
        
    def hide_background(self):
        """Hide background"""
        target_client = self.get_target_client()
        data = {
            'action': 'hide_background'
        }
        
        if self.mqtt_handler.send_command('hide_background', data, target_client):
            debug_print(f"📤 Sent hide background command to target: {target_client}")
        else:
            debug_print("❌ Failed to send hide background command")
            
    def apply_ranking(self):
        """Apply ranking data"""
        # Collect ranking data
        overlay_data = {'round': self.round_edit.text()}
        
        # Count actual ranks with data
        rank_count = 0
        for rank in self.rank_edits:
            if self.rank_edits[rank].text().strip():
                overlay_data[rank] = self.rank_edits[rank].text().strip()
                rank_count += 1
        
        # Collect positions
        positions = {}
        try:
            positions['round'] = self.round_pos_edit.text()
        except:
            positions['round'] = self.default_round_position
            
        for rank in self.rank_pos_edits:
            if self.rank_pos_edits[rank].text():
                positions[rank] = self.rank_pos_edits[rank].text()
                
        overlay_data['positions'] = positions
        
        # Font settings
        font_settings = {
            'font_name': self.rank_font_combo.currentText(),
            'rank_font_size': self.rank_font_size.value(),
            'round_font_size': self.rank_font_size.value(),
            'color': self.rank_font_color.currentText()
        }
        overlay_data['font_settings'] = font_settings
        
        debug_print(f"📤 Sending ranking data:")
        debug_print(f"   Round: {overlay_data.get('round', '')}")
        debug_print(f"   Ranks with data: {rank_count}")
        for rank in ['1st', '2nd', '3rd', '4th', '5th']:
            if rank in overlay_data:
                debug_print(f"   {rank}: {overlay_data[rank]}")
        
        target_client = self.get_target_client()
        if self.mqtt_handler.send_command('ranking', overlay_data, target_client):
            debug_print(f"✅ Sent ranking update with {rank_count} ranks to target: {target_client}")
        else:
            debug_print("❌ Failed to send ranking update")
            
    def apply_final_results(self):
        """Apply final results"""
        # Collect final results data
        overlay_data = {}
        for key in self.final_edits:
            if self.final_edits[key].text():
                overlay_data[key] = self.final_edits[key].text()
        
        # Collect positions
        positions = {}
        for key in self.final_pos_edits:
            if self.final_pos_edits[key].text():
                positions[key] = self.final_pos_edits[key].text()
                
        overlay_data['positions'] = positions
        
        # Font settings (use same as ranking but with different size)
        font_settings = {
            'font_name': self.rank_font_combo.currentText(),
            'font_size': self.final_font_size.value(),
            'color': self.rank_font_color.currentText()
        }
        overlay_data['font_settings'] = font_settings
        
        target_client = self.get_target_client()
        if self.mqtt_handler.send_command('final', overlay_data, target_client):
            debug_print(f"📤 Sent final results with {len([k for k in overlay_data if k not in ['positions', 'font_settings']])} positions to target: {target_client}")
        else:
            debug_print("❌ Failed to send final results")
            
    def request_client_info(self):
        """Request client information"""
        target_client = self.get_target_client()
        data = {'action': 'request_info'}
        if self.mqtt_handler.send_command('commands', data, target_client):
            debug_print(f"📤 Sent client info request to target: {target_client}")
            if hasattr(self, 'status_log'):
                self.status_log.append(f"[{time.strftime('%H:%M:%S')}] SENT: Client info request to {target_client}")
        else:
            debug_print("❌ Failed to send client info request")
            QMessageBox.warning(self, "Error", "Failed to send command - MQTT not connected")
            
    def test_connection(self):
        """Test MQTT connection"""
        target_client = self.get_target_client()
        data = {'action': 'test_connection', 'timestamp': datetime.now().isoformat()}
        if self.mqtt_handler.send_command('commands', data, target_client):
            debug_print(f"📤 Sent test connection command to target: {target_client}")
            if hasattr(self, 'debug_text'):
                self.debug_text.append(f"[{datetime.now().strftime('%H:%M:%S')}] Test connection sent to {target_client}")
            if hasattr(self, 'status_log'):
                self.status_log.append(f"[{time.strftime('%H:%M:%S')}] SENT: Test connection to {target_client}")
        else:
            debug_print("❌ Failed to send test connection")
            if hasattr(self, 'debug_text'):
                self.debug_text.append(f"[{datetime.now().strftime('%H:%M:%S')}] Test connection failed")
            QMessageBox.warning(self, "Error", "Failed to send command - MQTT not connected")
            
    def reconnect_mqtt(self):
        """Reconnect to MQTT broker"""
        if self.mqtt_handler:
            debug_print("🔄 Attempting MQTT reconnection...")
            self.mqtt_handler.disconnect()
            time.sleep(1)
            self.mqtt_handler.connect()
            
    def closeEvent(self, event):
        """Handle application close"""
        debug_print("🔚 Closing ScoShow Remote Control Super...")
        if self.mqtt_handler:
            self.mqtt_handler.disconnect()
        event.accept()
        
    # Image Viewer Methods
    def browse_image_folder(self):
        """Browse for image folder"""
        folder = QFileDialog.getExistingDirectory(self, "Select Image Folder")
        if folder:
            self.image_folder_edit.setText(folder)
            debug_print(f"📁 Image folder selected: {folder}")
            self.refresh_image_list()
    
    def refresh_image_list(self):
        """Refresh list of images in selected folder"""
        folder = self.image_folder_edit.text()
        if not folder or not os.path.exists(folder):
            self.image_list_combo.clear()
            self.image_list_combo.addItem("❌ No valid folder selected")
            return
        
        # Clear existing items
        self.image_list_combo.clear()
        
        # Scan for image files
        image_extensions = ['.jpg', '.jpeg', '.png', '.bmp', '.gif', '.tiff', '.webp']
        image_files = []
        
        try:
            for file in os.listdir(folder):
                if any(file.lower().endswith(ext) for ext in image_extensions):
                    image_files.append(file)
        except Exception as e:
            debug_print(f"❌ Error scanning folder: {e}")
            self.image_list_combo.addItem("❌ Error reading folder")
            return
        
        # Sort files
        image_files.sort()
        
        if image_files:
            self.image_list_combo.addItem("📁 Select an image...")
            for file in image_files:
                file_path = os.path.join(folder, file)
                try:
                    file_size = os.path.getsize(file_path)
                    size_str = self.format_file_size(file_size)
                    display_text = f"🖼️ {file} ({size_str})"
                    self.image_list_combo.addItem(display_text, file)
                except:
                    self.image_list_combo.addItem(f"🖼️ {file}", file)
            debug_print(f"✅ Found {len(image_files)} images")
        else:
            self.image_list_combo.addItem("❌ No images found in folder")
    
    def on_image_selection_changed(self, text):
        """Handle image selection change"""
        if not text or text.startswith("📁") or text.startswith("❌"):
            self.image_preview_label.setText("No image selected")
            self.image_info_label.setText("Select an image to view details...")
            return
        
        # Get the selected image data
        index = self.image_list_combo.currentIndex()
        if index > 0:  # Skip the first "Select..." item
            image_filename = self.image_list_combo.itemData(index)
            if image_filename:
                folder = self.image_folder_edit.text()
                image_path = os.path.join(folder, image_filename)
                self.load_image_preview(image_path, image_filename)
    
    def load_image_preview(self, image_path, filename):
        """Load and display image preview"""
        try:
            from PyQt5.QtGui import QPixmap
            
            # Load image
            pixmap = QPixmap(image_path)
            if not pixmap.isNull():
                # Scale image to fit preview
                scaled_pixmap = pixmap.scaled(300, 200, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.image_preview_label.setPixmap(scaled_pixmap)
                
                # Get image info
                file_size = os.path.getsize(image_path)
                size_str = self.format_file_size(file_size)
                dimensions = f"{pixmap.width()}x{pixmap.height()}"
                
                info_text = f"""
📄 File: {filename}
📐 Size: {dimensions} pixels
💾 File Size: {size_str}
📁 Path: {image_path}
                """
                self.image_info_label.setText(info_text.strip())
            else:
                self.image_preview_label.setText("❌ Failed to load image")
                self.image_info_label.setText("Error: Invalid image format")
                
        except Exception as e:
            debug_print(f"❌ Error loading image preview: {e}")
            self.image_preview_label.setText("❌ Preview error")
            self.image_info_label.setText(f"Error: {e}")
    
    def send_image_to_client(self):
        """Send selected image to client for storage"""
        index = self.image_list_combo.currentIndex()
        if index <= 0:
            QMessageBox.warning(self, "Warning", "Please select an image to send!")
            return
        
        image_filename = self.image_list_combo.itemData(index)
        if not image_filename:
            return
        
        folder = self.image_folder_edit.text()
        image_path = os.path.join(folder, image_filename)
        
        if not os.path.exists(image_path):
            QMessageBox.warning(self, "Error", "Image file not found!")
            return
        
        # Check file size (max 1500kB = 1,536,000 bytes)
        file_size = os.path.getsize(image_path)
        if file_size > 1536000:  # 1500kB
            QMessageBox.warning(self, "File Too Large", 
                              f"Image file is {file_size/1024:.1f}kB. Maximum allowed size is 1500kB.\n"
                              f"Please use a smaller image.")
            return

        debug_print(f"📥 Preparing to send image: {image_filename} ({file_size/1024:.1f}kB)")        # Show progress dialog
        progress = QMessageBox(self)
        progress.setWindowTitle("Sending Image")
        progress.setText(f"Preparing image '{image_filename}' for transfer...")
        progress.setStandardButtons(QMessageBox.NoButton)
        progress.show()
        QApplication.processEvents()
        
        try:
            # Read and encode image
            with open(image_path, 'rb') as f:
                image_data = f.read()
                encoded_data = base64.b64encode(image_data).decode('utf-8')
            
            progress.setText(f"Sending image '{image_filename}'...")
            QApplication.processEvents()
            
            # Send image
            target_client = self.get_target_client()
            send_data = {
                'action': 'receive_custom_image',
                'image_name': image_filename,
                'image_data': encoded_data
            }
            
            if self.mqtt_handler.send_command('custom_image_transfer', send_data, target_client):
                debug_print(f"📤 Sent image '{image_filename}' to target: {target_client}")
                progress.accept()
                QMessageBox.information(self, "Success", 
                                      f"Image '{image_filename}' sent successfully to {target_client}!")
                self.image_send_status_label.setText(f"✅ Image '{image_filename}' sent to {target_client}")
                self.image_send_status_label.setStyleSheet("color: green; font-weight: bold;")
            else:
                progress.accept()
                QMessageBox.warning(self, "Error", "Failed to send image!")
                self.image_send_status_label.setText("❌ Failed to send image")
                self.image_send_status_label.setStyleSheet("color: red; font-weight: bold;")
                
        except Exception as e:
            progress.accept()
            debug_print(f"❌ Error sending image: {e}")
            QMessageBox.warning(self, "Error", f"Failed to send image: {e}")
            self.image_send_status_label.setText(f"❌ Error: {e}")
            self.image_send_status_label.setStyleSheet("color: red; font-weight: bold;")
    
    def show_image_on_client(self):
        """Show selected image on client display"""
        index = self.image_list_combo.currentIndex()
        if index <= 0:
            QMessageBox.warning(self, "Warning", "Please select an image to show!")
            return
        
        image_filename = self.image_list_combo.itemData(index)
        if not image_filename:
            return
        
        debug_print(f"🖼️ Requesting to show image: {image_filename}")
        
        # Send show command
        target_client = self.get_target_client()
        show_data = {
            'action': 'show_custom_image',
            'image_name': image_filename
        }
        
        if self.mqtt_handler.send_command('custom_image_display', show_data, target_client):
            debug_print(f"📤 Sent show image command to target: {target_client}")
            self.image_send_status_label.setText(f"✅ Show command sent for '{image_filename}'")
            self.image_send_status_label.setStyleSheet("color: green; font-weight: bold;")
        else:
            debug_print("❌ Failed to send show image command")
            self.image_send_status_label.setText("❌ Failed to send show command")
            self.image_send_status_label.setStyleSheet("color: red; font-weight: bold;")
    
    def toggle_fullscreen_on_client(self):
        """Toggle fullscreen mode on client display"""
        debug_print("⛶ Requesting to toggle fullscreen mode")
        
        # Send toggle fullscreen command
        target_client = self.get_target_client()
        toggle_data = {
            'action': 'toggle_fullscreen'
        }
        
        if self.mqtt_handler.send_command('custom_image_display', toggle_data, target_client):
            debug_print(f"📤 Sent toggle fullscreen command to target: {target_client}")
            self.image_send_status_label.setText("✅ Toggle fullscreen command sent")
            self.image_send_status_label.setStyleSheet("color: green; font-weight: bold;")
        else:
            debug_print("❌ Failed to send toggle fullscreen command")
            self.image_send_status_label.setText("❌ Failed to send toggle fullscreen command")
            self.image_send_status_label.setStyleSheet("color: red; font-weight: bold;")
        
    # Library Management Methods
    def scan_libraries(self):
        """Scan for available background libraries"""
        debug_print("🔍 Scanning for background libraries...")
        
        # Clear existing items
        self.library_list_combo.clear()
        
        # Get current executable directory
        if hasattr(sys, '_MEIPASS'):
            exe_dir = os.path.dirname(sys.executable)
        else:
            exe_dir = os.path.dirname(os.path.abspath(__file__))
        
        libraries = []
        
        # Scan current directory and subdirectories for background folders
        for root, dirs, files in os.walk(exe_dir):
            # Check if this directory contains background files
            if self.is_valid_background_library(root):
                library_name = os.path.basename(root) if root != exe_dir else "background"
                relative_path = os.path.relpath(root, exe_dir)
                
                # Calculate library statistics
                image_files = [f for f in files if f.lower().endswith(('.jpg', '.png', '.jpeg', '.bmp'))]
                total_size = sum(os.path.getsize(os.path.join(root, f)) for f in image_files)
                
                libraries.append({
                    'name': library_name,
                    'path': root,
                    'relative': relative_path,
                    'file_count': len(image_files),
                    'size': total_size,
                    'files': image_files
                })
        
        # Sort libraries by name
        libraries.sort(key=lambda x: x['name'])
        
        if libraries:
            self.library_list_combo.addItem("📁 Select a library...")
            for lib in libraries:
                size_str = self.format_file_size(lib['size'])
                display_text = f"📚 {lib['name']} ({lib['file_count']} files, {size_str})"
                self.library_list_combo.addItem(display_text, lib)
            debug_print(f"✅ Found {len(libraries)} background libraries")
        else:
            self.library_list_combo.addItem("❌ No valid background libraries found")
            debug_print("❌ No valid background libraries found")
    
    def is_valid_background_library(self, folder_path):
        """Check if a folder contains valid background library files"""
        if not os.path.exists(folder_path):
            return False
        
        required_files = ["00", "01", "02"]
        valid_extensions = [".jpg", ".png", ".jpeg", ".bmp"]
        
        for required_file in required_files:
            found = False
            for ext in valid_extensions:
                if os.path.exists(os.path.join(folder_path, required_file + ext)):
                    found = True
                    break
            if not found:
                return False
        return True
    
    def format_file_size(self, size_bytes):
        """Format file size in human readable format"""
        if size_bytes == 0:
            return "0B"
        size_names = ["B", "KB", "MB", "GB"]
        import math
        i = int(math.floor(math.log(size_bytes, 1024)))
        p = math.pow(1024, i)
        s = round(size_bytes / p, 2)
        return f"{s} {size_names[i]}"
    
    def on_library_selection_changed(self, text):
        """Handle library selection change"""
        if not text or text.startswith("📁") or text.startswith("❌"):
            self.library_info_label.setText("Select a library to view details...")
            return
        
        # Get the selected library data
        index = self.library_list_combo.currentIndex()
        if index > 0:  # Skip the first "Select..." item
            library_data = self.library_list_combo.itemData(index)
            if library_data:
                info_text = f"""
📚 Library: {library_data['name']}
📁 Path: {library_data['relative']}
📄 Files: {library_data['file_count']} images
💾 Size: {self.format_file_size(library_data['size'])}
🖼️ Images: {', '.join(library_data['files'][:10])}{"..." if len(library_data['files']) > 10 else ""}
                """
                self.library_info_label.setText(info_text.strip())
    
    def add_new_library(self):
        """Add a new background library"""
        folder = QFileDialog.getExistingDirectory(self, "Select Background Library Folder")
        if folder and self.is_valid_background_library(folder):
            debug_print(f"📁 New library selected: {folder}")
            self.scan_libraries()  # Refresh the list
            QMessageBox.information(self, "Success", "Library added successfully!")
        elif folder:
            QMessageBox.warning(self, "Invalid Library", 
                              "The selected folder must contain at least 3 image files named 00, 01, and 02 with valid extensions (.jpg, .png, .jpeg, .bmp).")
    
    def remove_library(self):
        """Remove selected background library"""
        index = self.library_list_combo.currentIndex()
        if index <= 0:
            QMessageBox.warning(self, "Warning", "Please select a library to remove!")
            return
        
        library_data = self.library_list_combo.itemData(index)
        if not library_data:
            return
        
        # Confirm deletion
        reply = QMessageBox.question(self, "Confirm Removal", 
                                   f"Are you sure you want to remove library '{library_data['name']}'?\\n\\n"
                                   f"This will delete the folder: {library_data['path']}",
                                   QMessageBox.Yes | QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            try:
                import shutil
                shutil.rmtree(library_data['path'])
                debug_print(f"🗑️ Removed library: {library_data['path']}")
                self.scan_libraries()  # Refresh the list
                QMessageBox.information(self, "Success", "Library removed successfully!")
            except Exception as e:
                QMessageBox.warning(self, "Error", f"Failed to remove library: {e}")
    
    def send_library_list(self):
        """Send available library list to clients"""
        debug_print("📋 Sending library list to clients...")
        
        # Get current libraries
        libraries = []
        for i in range(1, self.library_list_combo.count()):  # Skip first item
            library_data = self.library_list_combo.itemData(i)
            if library_data:
                libraries.append({
                    'name': library_data['name'],
                    'file_count': library_data['file_count'],
                    'size': self.format_file_size(library_data['size'])
                })
        
        # Send library list
        target_client = self.get_target_client()
        list_data = {
            'action': 'send_library_list',
            'libraries': libraries
        }
        
        if self.mqtt_handler.send_command('library_management', list_data, target_client):
            debug_print(f"📤 Sent library list to target: {target_client}")
            self.send_status_label.setText(f"✅ Library list sent to {target_client}")
            self.send_status_label.setStyleSheet("color: green; font-weight: bold;")
        else:
            debug_print("❌ Failed to send library list")
            self.send_status_label.setText("❌ Failed to send library list")
            self.send_status_label.setStyleSheet("color: red; font-weight: bold;")
    
    def send_selected_library(self):
        """Send selected library to clients"""
        index = self.library_list_combo.currentIndex()
        if index <= 0:
            QMessageBox.warning(self, "Warning", "Please select a library to send!")
            return
        
        library_data = self.library_list_combo.itemData(index)
        if not library_data:
            return
        
        debug_print(f"📥 Preparing to send library: {library_data['name']}")
        
        # Show progress dialog
        progress = QMessageBox(self)
        progress.setWindowTitle("Sending Library")
        progress.setText(f"Preparing library '{library_data['name']}' for transfer...")
        progress.setStandardButtons(QMessageBox.NoButton)
        progress.show()
        QApplication.processEvents()
        
        try:
            # Encode library files
            library_files = {}
            library_path = library_data['path']
            
            for filename in library_data['files']:
                file_path = os.path.join(library_path, filename)
                if os.path.exists(file_path):
                    with open(file_path, 'rb') as f:
                        file_data = f.read()
                        library_files[filename] = base64.b64encode(file_data).decode('utf-8')
            
            progress.setText(f"Sending library '{library_data['name']}' ({len(library_files)} files)...")
            QApplication.processEvents()
            
            # Send library
            target_client = self.get_target_client()
            send_data = {
                'action': 'receive_library',
                'library_name': library_data['name'],
                'library_data': library_files
            }
            
            if self.mqtt_handler.send_command('library_transfer', send_data, target_client):
                debug_print(f"📤 Sent library '{library_data['name']}' to target: {target_client}")
                progress.accept()
                QMessageBox.information(self, "Success", 
                                      f"Library '{library_data['name']}' sent successfully to {target_client}!")
                self.send_status_label.setText(f"✅ Library '{library_data['name']}' sent to {target_client}")
                self.send_status_label.setStyleSheet("color: green; font-weight: bold;")
            else:
                progress.accept()
                QMessageBox.warning(self, "Error", "Failed to send library!")
                self.send_status_label.setText("❌ Failed to send library")
                self.send_status_label.setStyleSheet("color: red; font-weight: bold;")
                
        except Exception as e:
            progress.accept()
            debug_print(f"❌ Error sending library: {e}")
            QMessageBox.warning(self, "Error", f"Failed to send library: {e}")
            self.send_status_label.setText(f"❌ Error: {e}")
            self.send_status_label.setStyleSheet("color: red; font-weight: bold;")

def main():
    """Main application entry point"""
    print("🚀 Starting ScoShow Remote Control Super Enhanced Version")
    print("Console logging is enabled for debugging MQTT communication")
    print("=" * 60)
    
    app = QApplication(sys.argv)
    app.setApplicationName("ScoShow Remote Control Super")
    app.setApplicationVersion("2.0")
    
    try:
        debug_print("🎪 Starting ScoShow Remote Control Super...")
        window = ScoShowRemoteControlSuper()
        window.show()
        
        debug_print("✅ Application started successfully")
        sys.exit(app.exec_())
        
    except Exception as e:
        debug_print(f"❌ Fatal error: {e}")
        QMessageBox.critical(None, "Fatal Error", f"Application failed to start:\n{e}")
        sys.exit(1)

if __name__ == '__main__':
    main()
