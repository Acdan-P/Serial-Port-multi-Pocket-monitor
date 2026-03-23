#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pocket CT v4.1 Enhanced Test Script (English Version)
"""

import sys
import os

# Add current directory to path
sys.path.insert(0, os.path.dirname(__file__))

def main():
    """Main test function"""
    print("Starting Pocket CT v4.1 Enhanced Test")
    
    # Basic import test
    try:
        from pocketmon_v41_enhanced import EnhancedResearchMonitor, WindowLayoutManager
        print("[OK] Successfully imported enhanced modules")
    except ImportError as e:
        print(f"[ERROR] Module import failed: {e}")
        return
    
    # Test window layout manager
    print("\n[TEST] Testing window layout manager...")
    manager = WindowLayoutManager()
    
    test_cases = [1, 2, 4, 6, 12, 16, 20, 24]
    for window_count in test_cases:
        layout = manager.get_layout_config(window_count)
        print(f"  {window_count} windows -> {layout[0]}x{layout[1]} layout")
    
    # Test window size calculation
    width, height = manager.calculate_window_size(1200, 800, 2, 3)
    print(f"  Window size calculation: {width}x{height} pixels")
    
    # Test dependencies
    print("\n[TEST] Checking dependencies...")
    modules = ['PyQt5', 'pyqtgraph', 'serial', 'numpy', 'scipy', 'pandas', 'openpyxl']
    
    missing_modules = []
    for module in modules:
        try:
            __import__(module)
            print(f"  [OK] {module}")
        except ImportError:
            print(f"  [MISSING] {module}")
            missing_modules.append(module)
    
    if missing_modules:
        print(f"\n[WARNING] Missing modules: {', '.join(missing_modules)}")
        print("Install with: pip install " + " ".join(missing_modules))
    
    # Test COM port scanning
    print("\n[TEST] Testing COM port scanning...")
    try:
        import serial.tools.list_ports
        ports = list(serial.tools.list_ports.comports())
        print(f"  Found {len(ports)} ports:")
        
        com3_found = False
        for port in ports:
            print(f"    - {port.device}: {port.description}")
            if port.device == 'COM3':
                com3_found = True
                print(f"      [SPECIAL] COM3 port details:")
                print(f"        Description: {port.description}")
                print(f"        Hardware ID: {port.hwid}")
                
                # Simple connection test
                try:
                    import serial
                    test_conn = serial.Serial(port.device, 115200, timeout=0.5)
                    test_conn.close()
                    print(f"        [OK] Connection test successful")
                except Exception as e:
                    print(f"        [ISSUE] Connection problem: {e}")
                    print(f"        Suggestions: Check port usage, baud rate, drivers")
        
        if not com3_found:
            print("  [INFO] COM3 port not found")
            print("  Suggestions:")
            print("    - Check USB device connection")
            print("    - Check device drivers installation")
            print("    - Check device manager for port visibility")
    
    except Exception as e:
        print(f"  [ERROR] Port scanning failed: {e}")
    
    # Create output directory test
    print("\n[TEST] Testing data output functionality...")
    try:
        os.makedirs("data_output", exist_ok=True)
        print("  [OK] Data output directory created/verified")
    except Exception as e:
        print(f"  [ERROR] Failed to create output directory: {e}")
    
    print("\n[SUMMARY] New Features Summary:")
    print("  [NEW] Draggable window count slider (1,2,4,6,12,16,20,24)")
    print("  [NEW] Adaptive window layout system")
    print("  [FIX] Button control in locked state")
    print("  [NEW] Enhanced Excel export with original data column A")
    print("  [NEW] Complete CSV export with algorithm results")
    print("  [NEW] Beautified UI design")
    
    print("\n[ISSUES ADDRESSED]:")
    print("  [FIX] Disconnect/Clear buttons disabled when locked")
    print("  [FIX] COM3 port connection stability analysis")
    print("  [FIX] UI responsiveness improvements")
    
    print("\nTest completed!")
    print("To run the enhanced version: python pocketmon_v41_enhanced.py")

if __name__ == '__main__':
    main()