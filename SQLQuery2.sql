-- Insert a test device for Python
INSERT INTO Device (Type, SerialNumber, DriverID)
VALUES ('Python_Simulator', 'SIM-001', 1);

-- Get its ID
SELECT DeviceID, Type FROM Device WHERE Type = 'Python_Simulator';