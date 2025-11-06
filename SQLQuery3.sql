SELECT DeviceID, Type, SerialNumber FROM Device;

SELECT TOP 1 DeviceID FROM Device ORDER BY DeviceID DESC;

SELECT TOP 10 * FROM SensorReading ORDER BY Timestamp DESC;