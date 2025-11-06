-- Drop old columns if they exist (safe to run multiple times)
IF COL_LENGTH('SensorReading', 'EyeBlinkDuration') IS NOT NULL
    ALTER TABLE SensorReading DROP COLUMN EyeBlinkDuration;

IF COL_LENGTH('SensorReading', 'HeadTiltAngle') IS NOT NULL
    ALTER TABLE SensorReading DROP COLUMN HeadTiltAngle;

-- Add correct 7 sensor columns
ALTER TABLE SensorReading
ADD 
    IR_Value FLOAT NULL,
    AccelX FLOAT NULL,
    AccelY FLOAT NULL,
    AccelZ FLOAT NULL,
    GyroX FLOAT NULL,
    GyroY FLOAT NULL,
    GyroZ FLOAT NULL;